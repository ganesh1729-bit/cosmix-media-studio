from __future__ import annotations

import json
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any, Optional

from .models import CosmixError, ErrorCode, HealthStatus

_hw_enc_lock = threading.Lock()
_hw_enc_cache: Optional[str] = None
_hw_enc_checked = False


def _detect_hw_h264_encoder() -> Optional[str]:
    """Probe and cache the fastest working GPU H.264 encoder (NVENC/AMF/QSV)."""
    global _hw_enc_cache, _hw_enc_checked
    if _hw_enc_checked:
        return _hw_enc_cache
    with _hw_enc_lock:
        if _hw_enc_checked:
            return _hw_enc_cache
        if not shutil.which("ffmpeg"):
            _hw_enc_checked = True
            return None
        for enc in ("h264_nvenc", "h264_amf", "h264_qsv"):
            try:
                proc = subprocess.run(
                    [
                        "ffmpeg", "-nostdin", "-hide_banner", "-y",
                        "-f", "lavfi", "-i", "color=c=black:s=256x256:d=0.2",
                        "-c:v", enc, "-f", "null", "-",
                    ],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=6,
                    check=False,
                )
                if proc.returncode == 0:
                    _hw_enc_cache = enc
                    break
            except Exception:
                continue
        _hw_enc_checked = True
        return _hw_enc_cache


def _h264_encode_args(
    encoder: Optional[str],
    *,
    crf: int = 23,
    bitrate_kbps: Optional[int] = None,
    fast_cpu_preset: str = "veryfast",
) -> list[str]:
    """Build hardware or fast CPU H.264 encoder args for FFmpeg."""
    if encoder == "h264_nvenc":
        if bitrate_kbps:
            return [
                "-c:v", "h264_nvenc", "-preset", "p4", "-rc", "vbr",
                "-b:v", f"{bitrate_kbps}k",
                "-maxrate", f"{int(bitrate_kbps * 1.25)}k",
                "-bufsize", f"{int(bitrate_kbps * 2)}k",
            ]
        return ["-c:v", "h264_nvenc", "-preset", "p4", "-rc", "vbr", "-cq", str(crf)]
    if encoder == "h264_amf":
        if bitrate_kbps:
            return [
                "-c:v", "h264_amf", "-quality", "speed", "-rc", "vbr_latency",
                "-b:v", f"{bitrate_kbps}k",
                "-maxrate", f"{int(bitrate_kbps * 1.25)}k",
                "-bufsize", f"{int(bitrate_kbps * 2)}k",
            ]
        return [
            "-c:v", "h264_amf", "-quality", "speed", "-rc", "cqp",
            "-qp_i", str(crf), "-qp_p", str(crf),
        ]
    if encoder == "h264_qsv":
        if bitrate_kbps:
            return [
                "-c:v", "h264_qsv", "-preset", "veryfast",
                "-b:v", f"{bitrate_kbps}k",
                "-maxrate", f"{int(bitrate_kbps * 1.25)}k",
            ]
        return ["-c:v", "h264_qsv", "-preset", "veryfast", "-global_quality", str(crf)]

    if bitrate_kbps:
        return [
            "-c:v", "libx264", "-preset", fast_cpu_preset, "-threads", "0",
            "-b:v", f"{bitrate_kbps}k",
            "-maxrate", f"{int(bitrate_kbps * 1.25)}k",
            "-bufsize", f"{int(bitrate_kbps * 2)}k",
        ]
    return ["-c:v", "libx264", "-preset", fast_cpu_preset, "-threads", "0", "-crf", str(crf)]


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
    deno_path = shutil.which("deno") or shutil.which("deno", path=str(Path(sys.executable).parent))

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
    duration: Optional[float] = None
    raw_duration = fmt.get("duration")
    if raw_duration not in (None, "", "N/A"):
        try:
            duration = float(raw_duration)
        except (TypeError, ValueError):
            duration = None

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
        target.unlink(missing_ok=True)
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
        output_path.unlink(missing_ok=True)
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
        output_path.unlink(missing_ok=True)
        raise CosmixError("Timed out while extracting frame.", ErrorCode.NETWORK_ERROR, retryable=True) from exc
    except subprocess.CalledProcessError as exc:
        output_path.unlink(missing_ok=True)
        err_line = exc.stderr.strip().splitlines()[-1] if exc.stderr else str(exc)
        raise CosmixError(f"Frame extraction failed: {err_line}", ErrorCode.FFMPEG_ERROR) from exc

    if not output_path.exists() or output_path.stat().st_size == 0:
        output_path.unlink(missing_ok=True)
        raise CosmixError("No video frame found at the requested timestamp.", ErrorCode.FFMPEG_ERROR)

    return output_path


def merge_media_clips(
    clip_paths: list[Path],
    output_path: Path,
    media_type: str = "video",
) -> tuple[Path, dict[str, Any]]:
    """
    Concatenate two or more video or audio clips into one seamless, seekable file.
    Always normalizes PTS/DTS timestamps (setpts/asetpts) so overlapping, repeated,
    or yt-dlp-trimmed clips merge reliably in exact order with smooth browser seeking.
    """
    if len(clip_paths) < 2:
        raise CosmixError("Select at least 2 clips to merge.", ErrorCode.TRIM_INVALID)
    for p in clip_paths:
        if not p.exists() or not p.is_file():
            raise CosmixError("One or more selected clips are no longer available.", ErrorCode.UNAVAILABLE)

    output_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        hw_enc = _detect_hw_h264_encoder()
        candidates: list[Optional[str]] = [hw_enc, None] if hw_enc else [None]
        last_err = ""

        for enc in candidates:
            output_path.unlink(missing_ok=True)
            cmd = ["ffmpeg", "-nostdin", "-y"]
            for p in clip_paths:
                cmd.extend(["-i", str(p.resolve())])

            n = len(clip_paths)
            if media_type == "audio":
                parts: list[str] = []
                labels: list[str] = []
                for i in range(n):
                    parts.append(f"[{i}:a:0]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,asetpts=PTS-STARTPTS[a{i}]")
                    labels.append(f"[a{i}]")
                filt = ";".join(parts) + f";{''.join(labels)}concat=n={n}:v=0:a=1[aout]"
                cmd.extend(["-filter_complex", filt, "-map", "[aout]"])
                ext = output_path.suffix.lower()
                if ext == ".mp3":
                    cmd.extend(["-c:a", "libmp3lame", "-b:a", "192k"])
                elif ext == ".m4a":
                    cmd.extend(["-c:a", "aac", "-b:a", "192k"])
                cmd.append(str(output_path))
            else:
                infos = [probe_media(p) for p in clip_paths]
                first_info = infos[0]
                target_w = int(first_info.get("width") or 1280)
                target_h = int(first_info.get("height") or 720)
                target_w = max(2, target_w - (target_w % 2))
                target_h = max(2, target_h - (target_h % 2))
                any_audio = any(info.get("audio_codec") is not None for info in infos)

                parts = []
                labels = []
                for i, info in enumerate(infos):
                    parts.append(
                        f"[{i}:v:0]scale={target_w}:{target_h}:force_original_aspect_ratio=decrease,"
                        f"pad={target_w}:{target_h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30,"
                        f"format=yuv420p,setpts=PTS-STARTPTS[v{i}]"
                    )
                    if any_audio:
                        if info.get("audio_codec") is not None:
                            parts.append(
                                f"[{i}:a:0]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                                f"asetpts=PTS-STARTPTS[a{i}]"
                            )
                        else:
                            dur = max(0.1, float(info.get("duration") or 1.0))
                            parts.append(
                                f"anullsrc=r=48000:cl=stereo:d={dur:.3f},"
                                f"aformat=sample_fmts=fltp:channel_layouts=stereo,asetpts=PTS-STARTPTS[a{i}]"
                            )
                        labels.append(f"[v{i}][a{i}]")
                    else:
                        labels.append(f"[v{i}]")

                a_flag = 1 if any_audio else 0
                out_map = "[vout][aout]" if any_audio else "[vout]"
                filt = ";".join(parts) + f";{''.join(labels)}concat=n={n}:v=1:a={a_flag}{out_map}"
                cmd.extend(["-filter_complex", filt, "-map", "[vout]"])
                if any_audio:
                    cmd.extend(["-map", "[aout]", "-c:a", "aac", "-b:a", "160k", "-ar", "48000"])
                cmd.extend(_h264_encode_args(enc, crf=22, fast_cpu_preset="veryfast"))
                cmd.extend([
                    "-g", "30",
                    "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart",
                    str(output_path),
                ])

            proc = subprocess.run(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                timeout=180,
                check=False,
            )
            if proc.returncode == 0 and output_path.exists() and output_path.stat().st_size > 0:
                break
            last_err = proc.stderr.strip().splitlines()[-1] if proc.stderr else f"exit {proc.returncode}"
            if media_type == "audio":
                break
        else:
            output_path.unlink(missing_ok=True)
            raise CosmixError(f"FFmpeg merge failed: {last_err}", ErrorCode.FFMPEG_ERROR)
    except subprocess.TimeoutExpired as exc:
        output_path.unlink(missing_ok=True)
        raise CosmixError("Timed out while merging clips.", ErrorCode.FFMPEG_ERROR, retryable=True) from exc

    if not output_path.exists() or output_path.stat().st_size == 0:
        raise CosmixError("Merge completed, but no output file was produced.", ErrorCode.FFMPEG_ERROR)

    return output_path, probe_media(output_path)


def compress_video(
    input_path: Path,
    output_path: Path,
    preset: str = "balanced",
    target_size_mb: Optional[float] = None,
) -> tuple[Path, dict[str, Any]]:
    """
    Fast GPU-accelerated (NVENC/AMF/QSV with veryfast/superfast CPU fallback)
    video compression to universal H.264/AAC faststart MP4.
    Skips re-encoding immediately if target_size_mb is already met.
    """
    if not input_path.exists() or not input_path.is_file():
        raise CosmixError("Source video file not found.", ErrorCode.UNAVAILABLE)

    info = probe_media(input_path)
    duration = float(info.get("duration") or 0.0)
    has_audio = info.get("audio_codec") is not None
    src_h = int(info.get("height") or 0)
    src_bytes = input_path.stat().st_size

    # Instant pass-through if source is already smaller than requested target size
    if target_size_mb is not None and target_size_mb > 0 and info.get("is_universal_mp4"):
        if src_bytes <= int(float(target_size_mb) * 1024 * 1024):
            output_path.parent.mkdir(parents=True, exist_ok=True)
            if input_path.resolve() != output_path.resolve():
                shutil.copy2(input_path, output_path)
            return output_path, info

    output_path.parent.mkdir(parents=True, exist_ok=True)
    vf_filters: list[str] = []
    audio_args: list[str] = []
    bitrate_kbps: Optional[int] = None
    crf = 28
    cpu_preset = "veryfast"

    if target_size_mb is not None and target_size_mb > 0 and duration > 0:
        total_kbps = (float(target_size_mb) * 8192.0 / duration) * 0.92
        audio_kbps = 0 if not has_audio else (64 if total_kbps < 500 else 96)
        bitrate_kbps = max(120, int(total_kbps - audio_kbps))
        cpu_preset = "superfast"
        if bitrate_kbps < 350 and src_h > 480:
            vf_filters.append("scale=-2:480")
        elif bitrate_kbps < 900 and src_h > 720:
            vf_filters.append("scale=-2:720")
        elif src_h > 1080:
            vf_filters.append("scale=-2:1080")
        if has_audio:
            audio_args = ["-c:a", "aac", "-b:a", f"{audio_kbps}k", "-ar", "48000"]
    else:
        preset_key = (preset or "balanced").lower().strip()
        if preset_key == "light":
            crf, max_h, a_br, cpu_preset = 25, 1080, "128k", "veryfast"
        elif preset_key == "small":
            crf, max_h, a_br, cpu_preset = 32, 720, "80k", "superfast"
        else:
            crf, max_h, a_br, cpu_preset = 28, 1080, "96k", "veryfast"
        if src_h > max_h:
            vf_filters.append(f"scale=-2:{max_h}")
        if has_audio:
            audio_args = ["-c:a", "aac", "-b:a", a_br, "-ar", "48000"]

    hw_enc = _detect_hw_h264_encoder()
    candidates: list[Optional[str]] = [hw_enc, None] if hw_enc else [None]
    last_err = ""

    try:
        for enc in candidates:
            output_path.unlink(missing_ok=True)
            cmd = ["ffmpeg", "-nostdin", "-y", "-i", str(input_path.resolve())]
            if vf_filters:
                cmd.extend(["-vf", ",".join(vf_filters)])
            cmd.extend(_h264_encode_args(enc, crf=crf, bitrate_kbps=bitrate_kbps, fast_cpu_preset=cpu_preset))
            cmd.extend(["-g", "30", "-pix_fmt", "yuv420p"])
            cmd.extend(audio_args)
            cmd.extend(["-movflags", "+faststart", str(output_path)])

            proc = subprocess.run(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                timeout=120,
                check=False,
            )
            if proc.returncode == 0 and output_path.exists() and output_path.stat().st_size > 0:
                return output_path, probe_media(output_path)
            last_err = proc.stderr.strip().splitlines()[-1] if proc.stderr else f"exit {proc.returncode}"
    except subprocess.TimeoutExpired as exc:
        output_path.unlink(missing_ok=True)
        raise CosmixError("Timed out while compressing video.", ErrorCode.FFMPEG_ERROR, retryable=True) from exc

    output_path.unlink(missing_ok=True)
    raise CosmixError(f"FFmpeg compression failed: {last_err}", ErrorCode.FFMPEG_ERROR)
