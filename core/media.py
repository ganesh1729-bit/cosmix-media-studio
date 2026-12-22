from __future__ import annotations

import mimetypes
import re
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable, Optional

from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError, download_range_func

from .ffmpeg_ops import ensure_universal_mp4, grab_frame_from_stream, probe_media, video_to_gif
from .models import (
    Chapter,
    CosmixError,
    DownloadResult,
    ErrorCode,
    MediaInfo,
    QualityOption,
)
from .url_tools import parse_timestamp, parse_url, sanitize_filename

# Laptop-friendly resource guardrails (can be overridden per call)
MAX_UNTRIMMED_DURATION_SEC = 7200  # 2 hours
MAX_GIF_DURATION_SEC = 20.0
MAX_FILESIZE_MB = 1024  # 1 GB

_STANDARD_TIERS = (2160, 1440, 1080, 720, 480, 360)

_EXTRACTOR_DISPLAY_NAMES = {
    "youtube": "YouTube",
    "youtubetab": "YouTube",
    "instagram": "Instagram",
    "twitter": "X (Twitter)",
    "tiktok": "TikTok",
    "reddit": "Reddit",
    "facebook": "Facebook",
    "vimeo": "Vimeo",
    "twitch": "Twitch",
    "twitchclips": "Twitch",
    "twitchvod": "Twitch",
    "soundcloud": "SoundCloud",
    "pinterest": "Pinterest",
    "dailymotion": "Dailymotion",
    "bilibili": "Bilibili",
}

ProgressCallback = Callable[[dict[str, Any]], None]


def _base_ydl_opts(progress_callback: Optional[ProgressCallback] = None) -> dict[str, Any]:
    opts: dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "retries": 3,
        "fragment_retries": 3,
        "socket_timeout": 20,
        "concurrent_fragment_downloads": 3,
    }
    if progress_callback:
        opts["progress_hooks"] = [_make_progress_hook(progress_callback)]
    return opts


def _make_progress_hook(callback: ProgressCallback):
    def hook(data: dict[str, Any]) -> None:
        status = data.get("status")
        if status == "downloading":
            total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
            downloaded = data.get("downloaded_bytes") or 0
            percent = round((downloaded / total) * 100, 1) if total else None
            callback({
                "stage": "downloading",
                "percent": percent,
                "speed": data.get("speed"),
                "eta": data.get("eta"),
            })
        elif status == "finished":
            callback({"stage": "processing", "percent": 100.0})

    return hook


def map_download_error(err: Exception) -> CosmixError:
    """Translate raw yt-dlp errors into structured, friendly CosmixError objects."""
    if isinstance(err, CosmixError):
        return err

    msg = str(err)
    lower = msg.lower()
    if "private video" in lower or "login required" in lower or "only available to" in lower:
        return CosmixError("This content is private or requires an account login.", ErrorCode.PRIVATE)
    if "sign in to confirm your age" in lower or "age-restricted" in lower:
        return CosmixError("This video is age-restricted and cannot be downloaded without login.", ErrorCode.AGE_RESTRICTED)
    if "unsupported url" in lower:
        return CosmixError("This link is not from a supported media platform.", ErrorCode.UNSUPPORTED)
    if "http error 429" in lower or "confirm you're not a bot" in lower or "too many requests" in lower:
        return CosmixError(
            "Temporarily rate-limited by the platform. Wait a minute and try again.",
            ErrorCode.RATE_LIMITED,
            retryable=True,
        )
    if "video unavailable" in lower or "has been removed" in lower or "not available in your country" in lower:
        return CosmixError("This video is unavailable, deleted, or region-locked.", ErrorCode.UNAVAILABLE)
    if "timed out" in lower or "connection" in lower or "name resolution" in lower:
        return CosmixError("Network error while contacting the platform. Try again.", ErrorCode.NETWORK_ERROR, retryable=True)

    last_line = msg.splitlines()[-1] if msg.splitlines() else "Unknown download error."
    return CosmixError(f"Download failed: {last_line}", ErrorCode.UNKNOWN, retryable=True)


def _estimate_format_bytes(fmt: dict[str, Any], duration: Optional[float]) -> Optional[int]:
    size = fmt.get("filesize") or fmt.get("filesize_approx")
    if size:
        return int(size)
    bitrate_kbps = fmt.get("tbr") or fmt.get("vbr") or fmt.get("abr")
    if bitrate_kbps and duration:
        return int((float(bitrate_kbps) * 1000.0 / 8.0) * float(duration))
    return None


def _build_quality_options(
    formats: list[dict[str, Any]],
    duration: Optional[float],
) -> tuple[list[QualityOption], Optional[float]]:
    """Compute deduplicated resolution tiers with realistic file-size estimates."""
    audio_formats = [
        f for f in formats
        if f.get("acodec") not in (None, "none") and f.get("vcodec") in (None, "none")
    ]
    best_audio_bytes: Optional[int] = None
    if audio_formats:
        audio_sizes = [_estimate_format_bytes(f, duration) for f in audio_formats]
        valid_audio = [s for s in audio_sizes if s]
        if valid_audio:
            best_audio_bytes = max(valid_audio)

    video_formats = [
        f for f in formats
        if f.get("vcodec") not in (None, "none") and f.get("height")
    ]
    if not video_formats:
        audio_mb = round(best_audio_bytes / (1024 * 1024), 1) if best_audio_bytes else None
        return [], audio_mb

    max_height = max(int(f["height"]) for f in video_formats)
    tiers = [h for h in _STANDARD_TIERS if h <= max_height]
    if not tiers:
        tiers = sorted({int(f["height"]) for f in video_formats}, reverse=True)[:4]

    options: list[QualityOption] = []
    for tier in tiers:
        candidates = [f for f in video_formats if int(f["height"]) <= tier]
        if not candidates:
            continue
        exact_or_best_h = max(int(f["height"]) for f in candidates)
        tier_formats = [f for f in candidates if int(f["height"]) == exact_or_best_h]

        has_h264 = any(
            str(f.get("vcodec") or "").lower().startswith(("avc1", "h264"))
            for f in tier_formats
        )

        # Prefer H.264 stream for size estimate when present, else highest bitrate at this tier
        preferred = sorted(
            tier_formats,
            key=lambda f: (
                str(f.get("vcodec") or "").lower().startswith(("avc1", "h264")),
                float(f.get("tbr") or 0),
            ),
            reverse=True,
        )[0]

        est_bytes = _estimate_format_bytes(preferred, duration)
        if est_bytes is not None and preferred.get("acodec") in (None, "none") and best_audio_bytes:
            est_bytes += best_audio_bytes

        label = "4K (2160p)" if tier == 2160 else f"{tier}p"
        options.append(
            QualityOption(
                height=tier,
                label=label,
                estimated_size_bytes=est_bytes,
                estimated_size_mb=round(est_bytes / (1024 * 1024), 1) if est_bytes else None,
                has_h264=has_h264,
            )
        )

    audio_mb = round(best_audio_bytes / (1024 * 1024), 1) if best_audio_bytes else None
    return options, audio_mb


def _apply_trim(
    ydl_opts: dict[str, Any],
    start_time: Optional[str | int | float],
    end_time: Optional[str | int | float],
) -> tuple[Optional[float], Optional[float]]:
    start_sec = parse_timestamp(start_time)
    end_sec = parse_timestamp(end_time)
    if start_sec is None and end_sec is None:
        return None, None

    s = start_sec if start_sec is not None else 0.0
    e = end_sec if end_sec is not None else float("inf")
    if e <= s:
        raise CosmixError("End time must be greater than start time.", ErrorCode.TRIM_INVALID)

    ydl_opts["download_ranges"] = download_range_func(None, [(s, e)])
    ydl_opts["force_keyframes_at_cuts"] = True
    return s, e


def _guard_filter(is_trimmed: bool, max_duration: Optional[float]):
    """Abort live streams or over-long untrimmed videos before downloading bytes."""
    def check(info: dict[str, Any], *, incomplete: bool = False) -> Optional[str]:
        if info.get("is_live") or info.get("live_status") == "is_live":
            raise CosmixError(
                "Active live streams cannot be downloaded. Wait until the broadcast ends.",
                ErrorCode.LIVE_STREAM,
            )
        duration = info.get("duration")
        if not is_trimmed and max_duration and duration and float(duration) > max_duration:
            hrs = round(max_duration / 3600, 1)
            raise CosmixError(
                f"Untrimmed videos longer than {hrs}h are blocked. Use trim start/end times to grab a clip.",
                ErrorCode.LIMIT_EXCEEDED,
            )
        return None

    return check


def _resolve_output_file(info: dict[str, Any], output_dir: Path, preferred_ext: Optional[str] = None) -> Path:
    req = info.get("requested_downloads") or []
    if req and req[0].get("filepath"):
        candidate = Path(req[0]["filepath"])
        if candidate.exists():
            return candidate

    files = [p for p in output_dir.iterdir() if p.is_file()]
    if preferred_ext:
        matching = [p for p in files if p.suffix.lower() == preferred_ext.lower()]
        if matching:
            return max(matching, key=lambda p: p.stat().st_mtime)
    if files:
        return max(files, key=lambda p: p.stat().st_mtime)

    raise CosmixError("Download completed, but no output file was produced.", ErrorCode.UNKNOWN)


def _guess_mime(path: Path, default: str = "application/octet-stream") -> str:
    guessed, _ = mimetypes.guess_type(str(path))
    return guessed or default


def inspect_media(raw_input: str) -> MediaInfo:
    """
    Stage 2 authoritative inspection:
    Resolves redirects, confirms platform, estimates sizes per resolution,
    extracts chapters and subtitle languages — without downloading media.
    """
    parsed = parse_url(raw_input)
    ydl_opts = _base_ydl_opts()

    try:
        with YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(parsed.url, download=False)
    except Exception as exc:
        raise map_download_error(exc) from exc

    if not info:
        raise CosmixError("Could not extract metadata for this link.", ErrorCode.UNAVAILABLE)

    # If yt-dlp returned a playlist wrapper, inspect its first entry
    if info.get("_type") == "playlist" and info.get("entries"):
        first = next((e for e in info["entries"] if e), None)
        if not first:
            raise CosmixError("This playlist contains no accessible videos.", ErrorCode.UNAVAILABLE)
        info = first

    extractor_key = str(info.get("extractor_key") or "").lower()
    platform = _EXTRACTOR_DISPLAY_NAMES.get(
        extractor_key,
        parsed.platform if parsed.platform != "Web" else (info.get("extractor_key") or "Web"),
    )

    duration = float(info["duration"]) if info.get("duration") is not None else None
    formats = info.get("formats") or []
    qualities, est_audio_mb = _build_quality_options(formats, duration)

    chapters = [
        Chapter(
            title=str(ch.get("title") or f"Chapter {i + 1}"),
            start_time=float(ch.get("start_time") or 0.0),
            end_time=float(ch.get("end_time") or 0.0),
        )
        for i, ch in enumerate(info.get("chapters") or [])
        if ch.get("end_time") is not None
    ]

    manual_subs = sorted((info.get("subtitles") or {}).keys())
    auto_subs = sorted(k for k in (info.get("automatic_captions") or {}).keys() if k not in manual_subs)
    is_live = bool(info.get("is_live") or info.get("live_status") == "is_live")

    return MediaInfo(
        id=str(info.get("id") or "unknown"),
        url=parsed.url,
        title=str(info.get("title") or "Untitled Media"),
        uploader=str(info.get("uploader") or info.get("channel") or "Unknown"),
        platform=platform,
        content_type=parsed.content_type,
        duration=duration,
        thumbnail=info.get("thumbnail"),
        is_live=is_live,
        has_playlist=parsed.has_playlist,
        start_time=parsed.start_time,
        qualities=qualities,
        chapters=chapters,
        subtitles=manual_subs,
        auto_subtitles=auto_subs,
        estimated_audio_size_mb=est_audio_mb,
    )


def download_video(
    raw_input: str,
    output_dir: str | Path,
    quality: int = 1080,
    start_time: Optional[str | int | float] = None,
    end_time: Optional[str | int | float] = None,
    universal_mp4: bool = True,
    force_transcode_mp4: bool = False,
    max_untrimmed_duration: Optional[float] = MAX_UNTRIMMED_DURATION_SEC,
    progress_callback: Optional[ProgressCallback] = None,
) -> DownloadResult:
    """
    Download video (full or trimmed).
    - universal_mp4=True prefers native H.264/AAC MP4 streams (fast, plays on WhatsApp/iOS).
    - force_transcode_mp4=True re-encodes via FFmpeg only if the source lacked H.264.
    """
    parsed = parse_url(raw_input)
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    if universal_mp4:
        fmt = (
            f"bestvideo[vcodec^=avc1][height<={quality}]+bestaudio[ext=m4a]/"
            f"bestvideo[height<={quality}]+bestaudio/"
            f"best[height<={quality}]/best"
        )
    else:
        fmt = f"bestvideo[height<={quality}]+bestaudio/best[height<={quality}]/best"

    ydl_opts = _base_ydl_opts(progress_callback)
    ydl_opts.update({
        "outtmpl": str(out_dir / "%(title).80s.%(ext)s"),
        "format": fmt,
        "merge_output_format": "mp4",
        "restrictfilenames": False,
    })

    s, e = _apply_trim(ydl_opts, start_time, end_time)
    ydl_opts["match_filter"] = _guard_filter(is_trimmed=(s is not None or e is not None), max_duration=max_untrimmed_duration)

    try:
        with YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(parsed.url, download=True)
    except Exception as exc:
        raise map_download_error(exc) from exc

    file_path = _resolve_output_file(info, out_dir, preferred_ext=".mp4")
    if universal_mp4:
        if progress_callback:
            progress_callback({"stage": "checking_compatibility", "percent": 100.0})
        file_path, codec_info = ensure_universal_mp4(file_path, out_dir, force_transcode=force_transcode_mp4)
    else:
        codec_info = probe_media(file_path)

    return DownloadResult(
        filepath=file_path,
        filename=file_path.name,
        size_bytes=file_path.stat().st_size,
        mime_type=_guess_mime(file_path, "video/mp4"),
        media_type="video",
        codec_info=codec_info,
        duration=codec_info.get("duration") or info.get("duration"),
    )


def extract_audio(
    raw_input: str,
    output_dir: str | Path,
    start_time: Optional[str | int | float] = None,
    end_time: Optional[str | int | float] = None,
    audio_format: str = "mp3",
    bitrate: str = "192",
    embed_thumbnail: bool = True,
    max_untrimmed_duration: Optional[float] = MAX_UNTRIMMED_DURATION_SEC,
    progress_callback: Optional[ProgressCallback] = None,
) -> DownloadResult:
    """Extract clean MP3 or M4A audio with embedded cover art and metadata."""
    parsed = parse_url(raw_input)
    codec = audio_format.lower().strip()
    if codec not in ("mp3", "m4a", "wav"):
        raise CosmixError("Supported audio formats are mp3, m4a, and wav.", ErrorCode.INVALID_URL)

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    postprocessors: list[dict[str, Any]] = [
        {
            "key": "FFmpegExtractAudio",
            "preferredcodec": codec,
            "preferredquality": str(bitrate),
        }
    ]
    if embed_thumbnail and codec in ("mp3", "m4a"):
        postprocessors.extend([
            {"key": "FFmpegThumbnailsConvertor", "format": "jpg"},
            {"key": "EmbedThumbnail"},
        ])
    postprocessors.append({"key": "FFmpegMetadata"})

    ydl_opts = _base_ydl_opts(progress_callback)
    ydl_opts.update({
        "outtmpl": str(out_dir / "%(title).80s.%(ext)s"),
        "format": "bestaudio/best",
        "writethumbnail": embed_thumbnail and codec in ("mp3", "m4a"),
        "postprocessors": postprocessors,
    })

    s, e = _apply_trim(ydl_opts, start_time, end_time)
    ydl_opts["match_filter"] = _guard_filter(is_trimmed=(s is not None or e is not None), max_duration=max_untrimmed_duration)

    try:
        with YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(parsed.url, download=True)
    except Exception as exc:
        raise map_download_error(exc) from exc

    file_path = _resolve_output_file(info, out_dir, preferred_ext=f".{codec}")
    codec_info = probe_media(file_path)

    return DownloadResult(
        filepath=file_path,
        filename=file_path.name,
        size_bytes=file_path.stat().st_size,
        mime_type=_guess_mime(file_path, "audio/mpeg"),
        media_type="audio",
        codec_info=codec_info,
        duration=codec_info.get("duration") or info.get("duration"),
    )


def make_gif(
    raw_input: str,
    output_dir: str | Path,
    start_time: str | int | float = 0,
    end_time: str | int | float = 8,
    fps: int = 12,
    width: int = 480,
    max_duration: float = MAX_GIF_DURATION_SEC,
    max_size_mb: Optional[float] = 10.0,
    progress_callback: Optional[ProgressCallback] = None,
) -> DownloadResult:
    """Download a trimmed slice and convert it to a crisp, size-aware animated GIF."""
    start_sec = parse_timestamp(start_time)
    end_sec = parse_timestamp(end_time)
    start_val = 0.0 if start_sec is None else start_sec

    if end_sec is None or end_sec <= start_val:
        raise CosmixError("GIF mode requires valid start and end times (end > start).", ErrorCode.TRIM_INVALID)
    if (end_sec - start_val) > max_duration:
        raise CosmixError(
            f"GIF clips are capped at {int(max_duration)} seconds to keep files fast and shareable.",
            ErrorCode.LIMIT_EXCEEDED,
        )

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp_dir:
        clip = download_video(
            raw_input=raw_input,
            output_dir=tmp_dir,
            quality=720,
            start_time=start_val,
            end_time=end_sec,
            universal_mp4=True,
            force_transcode_mp4=False,
            progress_callback=progress_callback,
        )

        if progress_callback:
            progress_callback({"stage": "converting_gif", "percent": 100.0})

        gif_path = out_dir / f"{sanitize_filename(clip.filepath.stem)}.gif"
        video_to_gif(
            video_path=clip.filepath,
            output_path=gif_path,
            fps=fps,
            width=width,
            max_size_mb=max_size_mb,
        )

    return DownloadResult(
        filepath=gif_path,
        filename=gif_path.name,
        size_bytes=gif_path.stat().st_size,
        mime_type="image/gif",
        media_type="gif",
        duration=round(end_sec - start_val, 2),
    )


def grab_frame(
    raw_input: str,
    output_dir: str | Path,
    timestamp: str | int | float = 0,
    quality: int = 1080,
) -> DownloadResult:
    """
    Save a crisp PNG screenshot from any exact timestamp in the video.
    Attempts fast direct stream seeking first, then falls back to a 2-second trimmed clip.
    """
    parsed = parse_url(raw_input)
    ts = parse_timestamp(timestamp)
    ts_val = 0.0 if ts is None else ts

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    ydl_opts = _base_ydl_opts()
    ydl_opts["format"] = f"bestvideo[height<={quality}]/best[height<={quality}]/best"

    try:
        with YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(parsed.url, download=False)
    except Exception as exc:
        raise map_download_error(exc) from exc

    title = sanitize_filename(str(info.get("title") or "frame"))
    out_path = out_dir / f"{title}_{int(ts_val)}s.png"

    stream_url = info.get("url")
    headers = info.get("http_headers")

    if stream_url:
        try:
            grab_frame_from_stream(stream_url, ts_val, out_path, http_headers=headers)
            return DownloadResult(
                filepath=out_path,
                filename=out_path.name,
                size_bytes=out_path.stat().st_size,
                mime_type="image/png",
                media_type="image",
            )
        except CosmixError:
            pass  # Fall back to 2-second trimmed download

    with tempfile.TemporaryDirectory() as tmp_dir:
        clip = download_video(
            raw_input=parsed.url,
            output_dir=tmp_dir,
            quality=quality,
            start_time=ts_val,
            end_time=ts_val + 2.0,
            universal_mp4=True,
        )
        grab_frame_from_stream(str(clip.filepath), 0.0, out_path)

    return DownloadResult(
        filepath=out_path,
        filename=out_path.name,
        size_bytes=out_path.stat().st_size,
        mime_type="image/png",
        media_type="image",
    )


def strip_srt_to_text(raw_srt: str) -> str:
    """Convert raw SRT subtitle content into a clean, deduplicated plain-text transcript."""
    lines: list[str] = []
    for line in raw_srt.splitlines():
        stripped = line.strip()
        if not stripped or stripped.isdigit() or "-->" in stripped:
            continue
        clean = re.sub(r"<[^>]+>", "", stripped).strip()
        if clean and (not lines or lines[-1] != clean):
            lines.append(clean)
    return "\n".join(lines)


def download_subtitles(
    raw_input: str,
    output_dir: str | Path,
    lang: str = "en",
    as_text: bool = False,
) -> DownloadResult:
    """Download manual or auto-generated subtitles as .srt or clean .txt transcript."""
    parsed = parse_url(raw_input)
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    ydl_opts = _base_ydl_opts()
    ydl_opts.update({
        "outtmpl": str(out_dir / "%(title).80s.%(ext)s"),
        "skip_download": True,
        "writesubtitles": True,
        "writeautomaticsub": True,
        "subtitleslangs": [lang],
        "subtitlesformat": "srt/vtt/best",
        "postprocessors": [{"key": "FFmpegSubtitlesConvertor", "format": "srt"}],
    })

    try:
        with YoutubeDL(ydl_opts) as ydl:
            ydl.extract_info(parsed.url, download=True)
    except Exception as exc:
        raise map_download_error(exc) from exc

    srt_files = list(out_dir.glob("*.srt"))
    if not srt_files:
        raise CosmixError(
            f"No subtitles or captions found for language '{lang}'.",
            ErrorCode.SUBTITLE_NOT_FOUND,
        )

    srt_path = max(srt_files, key=lambda p: p.stat().st_mtime)
    if as_text:
        transcript = strip_srt_to_text(srt_path.read_text(encoding="utf-8", errors="replace"))
        txt_path = srt_path.with_suffix(".txt")
        txt_path.write_text(transcript, encoding="utf-8")
        srt_path.unlink(missing_ok=True)
        final_path = txt_path
        mime = "text/plain"
    else:
        final_path = srt_path
        mime = "application/x-subrip"

    return DownloadResult(
        filepath=final_path,
        filename=final_path.name,
        size_bytes=final_path.stat().st_size,
        mime_type=mime,
        media_type="subtitle",
    )


def download_thumbnail(raw_input: str, output_dir: str | Path) -> DownloadResult:
    """Save the video's full-resolution cover/thumbnail image."""
    meta = inspect_media(raw_input)
    if not meta.thumbnail:
        raise CosmixError("No thumbnail is available for this link.", ErrorCode.UNAVAILABLE)

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    ext = Path(urllib.parse.urlparse(meta.thumbnail).path).suffix.lower()
    if ext not in (".jpg", ".jpeg", ".png", ".webp"):
        ext = ".jpg"

    out_path = out_dir / f"{sanitize_filename(meta.title)}_thumbnail{ext}"
    req = urllib.request.Request(meta.thumbnail, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            out_path.write_bytes(resp.read())
    except Exception as exc:
        raise CosmixError(
            f"Failed to download thumbnail: {exc}",
            ErrorCode.NETWORK_ERROR,
            retryable=True,
        ) from exc

    return DownloadResult(
        filepath=out_path,
        filename=out_path.name,
        size_bytes=out_path.stat().st_size,
        mime_type=_guess_mime(out_path, "image/jpeg"),
        media_type="image",
    )
