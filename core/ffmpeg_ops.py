from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any, Optional

from .models import CosmixError, ErrorCode, HealthStatus


def _run_version_cmd(cmd: list[str]) -> Optional[str]:
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        output = (proc.stdout or proc.stderr or "").strip()
        return output.splitlines()[0] if output else None
    except Exception:
        return None


def health_check() -> HealthStatus:
    """Verify yt-dlp, FFmpeg, FFprobe, and Deno are installed and reachable."""
    yt_dlp_ver: Optional[str] = None
    try:
        import yt_dlp.version

        yt_dlp_ver = yt_dlp.version.__version__
    except Exception:
        yt_dlp_ver = None

    ffmpeg_path = shutil.which("ffmpeg")
    ffprobe_path = shutil.which("ffprobe")
    deno_path = shutil.which("deno")

    details: dict[str, str] = {}
    if yt_dlp_ver:
        details["yt_dlp"] = yt_dlp_ver
    if ffmpeg_path:
        details["ffmpeg"] = _run_version_cmd([ffmpeg_path, "-version"]) or ffmpeg_path
    if ffprobe_path:
        details["ffprobe"] = _run_version_cmd([ffprobe_path, "-version"]) or ffprobe_path
    if deno_path:
        details["deno"] = _run_version_cmd([deno_path, "--version"]) or deno_path

    ok = bool(yt_dlp_ver and ffmpeg_path and ffprobe_path)
    return HealthStatus(
        ok=ok,
        yt_dlp_version=yt_dlp_ver,
        ffmpeg_available=bool(ffmpeg_path),
        ffprobe_available=bool(ffprobe_path),
        deno_available=bool(deno_path),
        details=details,
    )


def probe_media(filepath: str | Path) -> dict[str, Any]:
    """Inspect codecs, dimensions, and duration of a media file using ffprobe."""
    path = Path(filepath)
    if not path.exists():
        raise CosmixError(f"Media file not found: {path.name}", ErrorCode.FFMPEG_ERROR)

    if not shutil.which("ffprobe"):
        return {}

    try:
        proc = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-print_format",
                "json",
                "-show_format",
                "-show_streams",
                str(path),
            ],
            capture_output=True,
            text=True,
            timeout=15,
            check=True,
        )
        data = json.loads(proc.stdout or "{}")
    except Exception:
        return {}

    streams = data.get("streams") or []
    fmt = data.get("format") or {}

    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)

    v_codec = v_stream.get("codec_name") if v_stream else None
    a_codec = a_stream.get("codec_name") if a_stream else None
    duration = float(fmt["duration"]) if fmt.get("duration") else None

    is_universal = (
        path.suffix.lower() == ".mp4"
        and v_codec == "h264"
        and a_codec in ("aac", None)
    )

    return {
        "video_codec": v_codec,
        "audio_codec": a_codec,
        "width": v_stream.get("width") if v_stream else None,
        "height": v_stream.get("height") if v_stream else None,
        "duration": duration,
        "is_universal_mp4": is_universal,
    }


def ensure_universal_mp4(
    filepath: Path,
    output_dir: Path,
    force_transcode: bool = False,
) -> tuple[Path, dict[str, Any]]:
    """
    Guarantee WhatsApp/iOS/Windows compatibility (H.264 + AAC + faststart MP4).
    - Already H.264/AAC MP4: returns immediately (0 extra CPU).
    - H.264/AAC in non-MP4 container: fast stream-copy remux.
    - Non-H.264 (e.g. VP9/AV1): transcodes only if force_transcode=True.
    """
    info = probe_media(filepath)
    if not info or info.get("is_universal_mp4"):
        return filepath, info

    v_codec = info.get("video_codec")
    a_codec = info.get("audio_codec")
    target = output_dir / f"{filepath.stem}_compat.mp4"

    if v_codec == "h264" and a_codec in ("aac", None):
        cmd = [
            "ffmpeg",
            "-y",
            "-i",
            str(filepath),
            "-c",
            "copy",
            "-movflags",
            "+faststart",
            str(target),
        ]
    elif force_transcode:
        cmd = [
            "ffmpeg",
            "-y",
            "-i",
            str(filepath),
            "-c:v",
            "libx264",
            "-preset",
            "fast",
            "-crf",
            "23",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-movflags",
            "+faststart",
            str(target),
        ]
    else:
        return filepath, info

    try:
        subprocess.run(
            cmd,
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
    except subprocess.CalledProcessError as exc:
        raise CosmixError(
            f"FFmpeg MP4 conversion failed: {exc.stderr.strip().splitlines()[-1] if exc.stderr else exc}",
            ErrorCode.FFMPEG_ERROR,
        ) from exc

    if filepath.exists() and filepath != target:
        filepath.unlink(missing_ok=True)
    final_path = output_dir / f"{filepath.stem}.mp4"
    target.replace(final_path)
    return final_path, probe_media(final_path)


def _render_gif_pass(video_path: Path, output_path: Path, fps: int, width: int) -> None:
    vf = (
        f"fps={fps},scale={width}:-1:flags=lanczos,"
        f"split[s0][s1];[s0]palettegen=stats_mode=diff[p];[s1][p]paletteuse=dither=bayer"
    )
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(video_path), "-vf", vf, "-loop", "0", str(output_path)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
    except subprocess.CalledProcessError as exc:
        err_line = exc.stderr.strip().splitlines()[-1] if exc.stderr else str(exc)
        raise CosmixError(f"FFmpeg GIF conversion failed: {err_line}", ErrorCode.FFMPEG_ERROR) from exc


def video_to_gif(
    video_path: Path,
    output_path: Path,
    fps: int = 12,
    width: int = 480,
    max_size_mb: Optional[float] = None,
) -> Path:
    """
    Convert a video clip to a sharp palette-optimized GIF.
    If max_size_mb is set (e.g., 8.0 or 10.0 for Discord/WhatsApp), adaptively
    steps down width/fps if the first pass exceeds the target size.
    """
    fps = max(5, min(30, int(fps)))
    width = max(160, min(960, int(width)))
    _render_gif_pass(video_path, output_path, fps=fps, width=width)

    if max_size_mb is not None and max_size_mb > 0:
        limit_bytes = int(max_size_mb * 1024 * 1024)
        for scale_factor, fps_factor in ((0.75, 0.8), (0.6, 0.7)):
            if output_path.stat().st_size <= limit_bytes:
                break
            next_w = max(240, int(width * scale_factor))
            next_fps = max(8, int(fps * fps_factor))
            _render_gif_pass(video_path, output_path, fps=next_fps, width=next_w)

    return output_path


def grab_frame_from_stream(
    stream_url: str,
    timestamp: float,
    output_path: Path,
    http_headers: Optional[dict[str, str]] = None,
) -> Path:
    """Extract a single crisp PNG frame at a timestamp directly from a media URL or file."""
    cmd = ["ffmpeg", "-y"]
    if http_headers and stream_url.startswith(("http://", "https://")):
        header_blob = "".join(f"{k}: {v}\r\n" for k, v in http_headers.items())
        cmd.extend(["-headers", header_blob])

    cmd.extend([
        "-ss",
        f"{max(0.0, float(timestamp)):.3f}",
        "-i",
        stream_url,
        "-frames:v",
        "1",
        "-q:v",
        "2",
        str(output_path),
    ])

    try:
        subprocess.run(
            cmd,
            check=True,
            timeout=30,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
    except subprocess.TimeoutExpired as exc:
        raise CosmixError("Timed out while extracting frame.", ErrorCode.NETWORK_ERROR, retryable=True) from exc
    except subprocess.CalledProcessError as exc:
        err_line = exc.stderr.strip().splitlines()[-1] if exc.stderr else str(exc)
        raise CosmixError(f"Frame extraction failed: {err_line}", ErrorCode.FFMPEG_ERROR) from exc

    if not output_path.exists() or output_path.stat().st_size == 0:
        raise CosmixError("No video frame found at the requested timestamp.", ErrorCode.FFMPEG_ERROR)

    return output_path
