"""Cosmix Core — decoupled media inspection, downloading, and FFmpeg engine."""

from .ffmpeg_ops import (
    ensure_universal_mp4,
    health_check,
    probe_media,
    video_to_gif,
)
from .media import (
    MAX_FILESIZE_MB,
    MAX_GIF_DURATION_SEC,
    MAX_UNTRIMMED_DURATION_SEC,
    download_subtitles,
    download_thumbnail,
    download_video,
    extract_audio,
    grab_frame,
    inspect_media,
    make_gif,
)
from .models import (
    Chapter,
    CosmixError,
    DownloadResult,
    ErrorCode,
    HealthStatus,
    MediaInfo,
    ParsedUrl,
    QualityOption,
)
from .url_tools import (
    format_timestamp,
    parse_timestamp,
    parse_url,
    sanitize_filename,
)

__all__ = [
    # Guardrail constants
    "MAX_FILESIZE_MB",
    "MAX_GIF_DURATION_SEC",
    "MAX_UNTRIMMED_DURATION_SEC",
    # Models & errors
    "Chapter",
    "CosmixError",
    "DownloadResult",
    "ErrorCode",
    "HealthStatus",
    "MediaInfo",
    "ParsedUrl",
    "QualityOption",
    # URL & time utilities
    "format_timestamp",
    "parse_timestamp",
    "parse_url",
    "sanitize_filename",
    # FFmpeg & health utilities
    "ensure_universal_mp4",
    "health_check",
    "probe_media",
    "video_to_gif",
    # Media operations
    "download_subtitles",
    "download_thumbnail",
    "download_video",
    "extract_audio",
    "grab_frame",
    "inspect_media",
    "make_gif",
]
