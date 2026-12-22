from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Optional


class ErrorCode(str, Enum):
    INVALID_URL = "INVALID_URL"
    BLOCKED_HOST = "BLOCKED_HOST"
    PRIVATE = "PRIVATE"
    AGE_RESTRICTED = "AGE_RESTRICTED"
    UNAVAILABLE = "UNAVAILABLE"
    RATE_LIMITED = "RATE_LIMITED"
    LIVE_STREAM = "LIVE_STREAM"
    UNSUPPORTED = "UNSUPPORTED"
    TRIM_INVALID = "TRIM_INVALID"
    LIMIT_EXCEEDED = "LIMIT_EXCEEDED"
    SUBTITLE_NOT_FOUND = "SUBTITLE_NOT_FOUND"
    FFMPEG_ERROR = "FFMPEG_ERROR"
    NETWORK_ERROR = "NETWORK_ERROR"
    UNKNOWN = "UNKNOWN"


class CosmixError(Exception):
    """Structured, user-facing exception raised across Cosmix core."""

    def __init__(
        self,
        message: str,
        code: ErrorCode = ErrorCode.UNKNOWN,
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.retryable = retryable

    def to_dict(self) -> dict[str, Any]:
        return {
            "error": self.message,
            "code": self.code.value,
            "retryable": self.retryable,
        }


@dataclass(slots=True)
class ParsedUrl:
    """Result of Stage 1 instant URL extraction and platform detection (0 ms)."""

    raw_input: str
    url: str
    platform: str
    content_type: str
    start_time: Optional[float] = None
    has_playlist: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class QualityOption:
    """Selectable video resolution tier with estimated download size."""

    height: int
    label: str
    estimated_size_bytes: Optional[int] = None
    estimated_size_mb: Optional[float] = None
    has_h264: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class Chapter:
    """Clickable video chapter marker for 1-click clip trimming."""

    title: str
    start_time: float
    end_time: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class MediaInfo:
    """Full metadata returned by inspect_media() before downloading any file."""

    id: str
    url: str
    title: str
    uploader: str
    platform: str
    content_type: str
    duration: Optional[float] = None
    thumbnail: Optional[str] = None
    is_live: bool = False
    has_playlist: bool = False
    start_time: Optional[float] = None
    qualities: list[QualityOption] = field(default_factory=list)
    chapters: list[Chapter] = field(default_factory=list)
    subtitles: list[str] = field(default_factory=list)
    auto_subtitles: list[str] = field(default_factory=list)
    estimated_audio_size_mb: Optional[float] = None
    is_gif: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class DownloadResult:
    """Metadata for a finished output file ready to stream to the user."""

    filepath: Path
    filename: str
    size_bytes: int
    mime_type: str
    media_type: str  # "video" | "audio" | "gif" | "image" | "subtitle"
    codec_info: dict[str, Any] = field(default_factory=dict)
    duration: Optional[float] = None

    @property
    def size_mb(self) -> float:
        return round(self.size_bytes / (1024 * 1024), 2)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["filepath"] = str(self.filepath)
        data["size_mb"] = self.size_mb
        return data


@dataclass(slots=True)
class HealthStatus:
    """Startup readiness check for yt-dlp, FFmpeg, FFprobe, and Deno."""

    ok: bool
    yt_dlp_version: Optional[str]
    ffmpeg_available: bool
    ffprobe_available: bool
    deno_available: bool
    details: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
