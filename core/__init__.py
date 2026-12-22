"""Cosmix Core — decoupled media inspection, downloading, and FFmpeg engine."""

from .ffmpeg_ops import (
    compress_video,
    ensure_universal_mp4,
    health_check,
    merge_media_clips,
    probe_media,
    video_to_gif,
)
from .media import (
    MAX_FILESIZE_MB,
    MAX_GIF_DURATION_SEC,
    MAX_UNTRIMMED_DURATION_SEC,
    clear_inspect_cache,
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
    clean_media_title,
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
    "clean_media_title",
    "format_timestamp",
    "parse_timestamp",
    "parse_url",
    "sanitize_filename",
    # FFmpeg & health utilities
    "compress_video",
    "ensure_universal_mp4",
    "health_check",
    "merge_media_clips",
    "probe_media",
    "video_to_gif",
    # Media operations
    "clear_inspect_cache",
    "download_subtitles",
    "download_thumbnail",
    "download_video",
    "extract_audio",
    "grab_frame",
    "inspect_media",
    "make_gif",
]
