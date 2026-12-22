"""Bounded background job manager for Cosmix with UUIDv4 validation and TTL cleanup."""

from __future__ import annotations

import logging
import re
import shutil
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, Optional

import core

logger = logging.getLogger("cosmix.jobs")

JobMode = Literal["video", "audio", "gif", "frame", "subtitles", "thumbnail", "merge", "compress"]
JobStatus = Literal["queued", "running", "ready", "error"]

DEFAULT_TEMP_DIR = Path(__file__).resolve().parent / "temp_jobs"
MAX_WORKERS = 3
JOB_TTL_SECONDS = 30 * 60  # 30 minutes
SWEEP_INTERVAL_SECONDS = 5 * 60  # 5 minutes

_STAGE_LABELS: dict[str, str] = {
    "queued": "Queued",
    "starting": "Starting",
    "downloading": "Downloading",
    "processing": "Processing",
    "checking_compatibility": "Checking compatibility",
    "converting_gif": "Converting GIF",
    "extracting_frame": "Extracting frame",
    "downloading_subtitles": "Downloading subtitles",
    "downloading_thumbnail": "Downloading thumbnail",
    "merging": "Merging clips",
    "compressing": "Compressing video",
    "ready": "Ready",
    "error": "Error",
}

_PROJECT_ROOT = Path(__file__).resolve().parent
_WIN_PATH_RE = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[\\/](?:[^\\/\"'<>|\r\n]+[\\/])*[^\s\"'<>|\r\n]+")
_UNIX_TMP_RE = re.compile(r"(?:/[\w.\-]+){2,}/temp_jobs/[^\s\"'<>|]*")


def sanitize_error_message(message: str) -> str:
    """Strip any accidental local filesystem paths from user-facing error text."""
    cleaned = message or "Unexpected error."
    for root in (str(_PROJECT_ROOT), str(_PROJECT_ROOT).replace("\\", "/")):
        if root in cleaned:
            cleaned = re.sub(re.escape(root) + r"[^\r\n\"'<>|]*", "[local path]", cleaned)
    cleaned = _WIN_PATH_RE.sub("[local path]", cleaned)
    cleaned = _UNIX_TMP_RE.sub("[local path]", cleaned)
    return cleaned


def validate_job_id(job_id: str) -> str:
    """Strictly validate canonical lowercase UUIDv4 strings to prevent path traversal."""
    if not isinstance(job_id, str):
        raise core.CosmixError("Invalid job ID format.", core.ErrorCode.INVALID_URL)
    try:
        parsed = uuid.UUID(job_id)
    except (ValueError, AttributeError, TypeError) as exc:
        raise core.CosmixError("Invalid job ID format.", core.ErrorCode.INVALID_URL) from exc
    if parsed.version != 4 or str(parsed) != job_id.lower():
        raise core.CosmixError("Invalid job ID format.", core.ErrorCode.INVALID_URL)
    return str(parsed)


class JobNotFoundError(Exception):
    """Raised when a syntactically valid job_id does not exist or has expired."""


@dataclass
class JobRecord:
    job_id: str
    mode: JobMode
    status: JobStatus = "queued"
    stage: str = "queued"
    percent: Optional[float] = 0.0
    speed: Optional[float] = None
    eta: Optional[int] = None
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    filepath: Optional[Path] = None
    result: Optional[dict[str, Any]] = None
    error: Optional[str] = None
    code: Optional[str] = None
    retryable: bool = False

    def to_public_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "job_id": self.job_id,
            "mode": self.mode,
            "status": self.status,
            "stage": self.stage,
            "stage_label": _STAGE_LABELS.get(self.stage, self.stage.replace("_", " ").capitalize()),
            "percent": self.percent,
            "speed": self.speed,
            "eta": self.eta,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "result": self.result,
        }
        if self.status == "error":
            payload["error"] = self.error or "Job failed."
            payload["code"] = self.code or core.ErrorCode.UNKNOWN.value
            payload["retryable"] = self.retryable
        return payload


class JobManager:
    """Thread-safe bounded executor managing ephemeral Cosmix media jobs."""

    def __init__(
        self,
        base_dir: Path = DEFAULT_TEMP_DIR,
        max_workers: int = MAX_WORKERS,
        ttl_seconds: int = JOB_TTL_SECONDS,
        sweep_interval_seconds: int = SWEEP_INTERVAL_SECONDS,
    ) -> None:
        self.base_dir = Path(base_dir).resolve()
        self.max_workers = max_workers
        self.ttl_seconds = ttl_seconds
        self.sweep_interval_seconds = sweep_interval_seconds

        self._lock = threading.Lock()
        self._jobs: dict[str, JobRecord] = {}
        self._executor: Optional[ThreadPoolExecutor] = None
        self._stop_event = threading.Event()
        self._sweeper_thread: Optional[threading.Thread] = None
        self._started = False

    def start(self) -> None:
        with self._lock:
            if self._started:
                return
            self._stop_event.clear()
            self._wipe_base_dir()
            self._executor = ThreadPoolExecutor(
                max_workers=self.max_workers,
                thread_name_prefix="cosmix-worker",
            )
            self._sweeper_thread = threading.Thread(
                target=self._sweeper_loop,
                name="cosmix-sweeper",
                daemon=True,
            )
            self._sweeper_thread.start()
            self._started = True

    def shutdown(self) -> None:
        self._stop_event.set()
        with self._lock:
            executor = self._executor
            sweeper = self._sweeper_thread
            self._executor = None
            self._sweeper_thread = None
            self._started = False

        if executor is not None:
            executor.shutdown(wait=False, cancel_futures=True)
        if sweeper is not None and sweeper.is_alive():
            sweeper.join(timeout=2.0)

    def _wipe_base_dir(self) -> None:
        self.base_dir.mkdir(parents=True, exist_ok=True)
        for entry in list(self.base_dir.iterdir()):
            try:
                if entry.is_dir():
                    shutil.rmtree(entry, ignore_errors=True)
                else:
                    entry.unlink(missing_ok=True)
            except OSError:
                logger.warning("Could not remove stale temp entry during startup.")

    def _job_dir(self, job_id: str) -> Path:
        valid_id = validate_job_id(job_id)
        candidate = (self.base_dir / valid_id).resolve()
        if not candidate.is_relative_to(self.base_dir) or candidate == self.base_dir:
            raise core.CosmixError("Invalid job path.", core.ErrorCode.BLOCKED_HOST)
        return candidate

    def _safe_remove_dir(self, job_dir: Path) -> None:
        try:
            resolved = job_dir.resolve()
            if resolved.is_relative_to(self.base_dir) and resolved != self.base_dir and resolved.exists():
                shutil.rmtree(resolved, ignore_errors=True)
        except OSError:
            pass

    def _sweeper_loop(self) -> None:
        while not self._stop_event.wait(self.sweep_interval_seconds):
            self.cleanup_expired()

    def cleanup_expired(self, now: Optional[float] = None) -> int:
        current = time.time() if now is None else now
        cutoff = current - self.ttl_seconds
        expired_ids: list[str] = []

        with self._lock:
            for job_id, rec in list(self._jobs.items()):
                if rec.status in ("ready", "error") and rec.updated_at < cutoff:
                    expired_ids.append(job_id)
                    self._jobs.pop(job_id, None)

        for job_id in expired_ids:
            self._safe_remove_dir(self.base_dir / job_id)

        # Also remove any orphaned directories older than TTL
        if self.base_dir.exists():
            with self._lock:
                known_ids = set(self._jobs.keys())
            for entry in list(self.base_dir.iterdir()):
                if not entry.is_dir() or entry.name in known_ids:
                    continue
                try:
                    if entry.stat().st_mtime < cutoff:
                        self._safe_remove_dir(entry)
                except OSError:
                    pass

        return len(expired_ids)

    def counts(self) -> dict[str, int]:
        with self._lock:
            active = sum(1 for r in self._jobs.values() if r.status == "running")
            queued = sum(1 for r in self._jobs.values() if r.status == "queued")
            return {"active_jobs": active, "queued_jobs": queued}

    def submit_job(self, mode: JobMode, params: dict[str, Any]) -> dict[str, str]:
        if not self._started or self._executor is None:
            self.start()

        job_id = str(uuid.uuid4())
        record = JobRecord(job_id=job_id, mode=mode, status="queued", stage="queued", percent=0.0)
        with self._lock:
            self._jobs[job_id] = record
            executor = self._executor

        assert executor is not None
        executor.submit(self._run_job, job_id, mode, dict(params))
        return {"job_id": job_id, "status": "queued"}

    def get_job(self, job_id: str) -> dict[str, Any]:
        valid_id = validate_job_id(job_id)
        with self._lock:
            rec = self._jobs.get(valid_id)
            if rec is None:
                raise JobNotFoundError(valid_id)
            return rec.to_public_dict()

    def resolve_download_path(self, job_id: str) -> tuple[Path, str, str]:
        valid_id = validate_job_id(job_id)
        job_dir = self._job_dir(valid_id)

        with self._lock:
            rec = self._jobs.get(valid_id)
            if rec is None:
                raise JobNotFoundError(valid_id)
            if rec.status != "ready" or rec.filepath is None or rec.result is None:
                raise core.CosmixError("This job output is not ready for download.", core.ErrorCode.UNAVAILABLE)
            target = rec.filepath.resolve()
            filename = str(rec.result["filename"])
            mime_type = str(rec.result["mime_type"])

        if not target.is_relative_to(job_dir) or not target.is_file():
            raise JobNotFoundError(valid_id)
        return target, filename, mime_type

    def _update_progress(self, job_id: str, event: dict[str, Any]) -> None:
        stage = str(event.get("stage") or "processing")
        percent = event.get("percent")
        speed = event.get("speed")
        eta = event.get("eta")

        with self._lock:
            rec = self._jobs.get(job_id)
            if rec is None:
                return
            rec.status = "running"
            rec.stage = stage
            if percent is not None:
                rec.percent = max(0.0, min(100.0, float(percent)))
            rec.speed = float(speed) if isinstance(speed, (int, float)) else None
            rec.eta = int(eta) if isinstance(eta, (int, float)) else None
            rec.updated_at = time.time()

    def _run_job(self, job_id: str, mode: JobMode, params: dict[str, Any]) -> None:
        job_dir = self._job_dir(job_id)
        job_dir.mkdir(parents=True, exist_ok=True)

        def on_progress(event: dict[str, Any]) -> None:
            self._update_progress(job_id, event)

        self._update_progress(job_id, {"stage": "starting", "percent": 0.0})

        try:
            url = params["url"]
            if mode == "video":
                result = core.download_video(
                    raw_input=url,
                    output_dir=job_dir,
                    quality=params.get("quality", 1080),
                    start_time=params.get("start_time"),
                    end_time=params.get("end_time"),
                    universal_mp4=params.get("universal_mp4", True),
                    force_transcode_mp4=params.get("force_transcode_mp4", False),
                    progress_callback=on_progress,
                    compress=params.get("compress", False),
                    compress_preset=params.get("compress_preset", "balanced"),
                    target_size_mb=params.get("target_size_mb"),
                )
            elif mode == "audio":
                result = core.extract_audio(
                    raw_input=url,
                    output_dir=job_dir,
                    start_time=params.get("start_time"),
                    end_time=params.get("end_time"),
                    audio_format=params.get("audio_format", "mp3"),
                    bitrate=str(params.get("bitrate", "192")),
                    embed_thumbnail=params.get("embed_thumbnail", True),
                    progress_callback=on_progress,
                )
            elif mode == "gif":
                result = core.make_gif(
                    raw_input=url,
                    output_dir=job_dir,
                    start_time=params.get("start_time"),
                    end_time=params.get("end_time"),
                    fps=params.get("fps", 12),
                    width=params.get("width", 480),
                    max_size_mb=params.get("max_size_mb", 10.0),
                    progress_callback=on_progress,
                )
            elif mode == "frame":
                on_progress({"stage": "extracting_frame", "percent": 50.0})
                result = core.grab_frame(
                    raw_input=url,
                    output_dir=job_dir,
                    timestamp=params.get("timestamp", 0),
                    quality=params.get("quality", 1080),
                )
            elif mode == "subtitles":
                on_progress({"stage": "downloading_subtitles", "percent": 50.0})
                result = core.download_subtitles(
                    raw_input=url,
                    output_dir=job_dir,
                    lang=params.get("lang", "en"),
                    as_text=params.get("as_text", False),
                )
            elif mode == "thumbnail":
                on_progress({"stage": "downloading_thumbnail", "percent": 50.0})
                result = core.download_thumbnail(
                    raw_input=url,
                    output_dir=job_dir,
                )
            elif mode == "merge":
                clip_job_ids = params.get("clip_job_ids") or []
                if len(clip_job_ids) < 2:
                    raise core.CosmixError("Select at least 2 ready clips to merge.", core.ErrorCode.TRIM_INVALID)
                on_progress({"stage": "merging", "percent": 35.0})
                clip_paths: list[Path] = []
                detected_type = "video"
                first_ext = ".mp4"
                first_stem = "cosmix_merged"
                for idx, cid in enumerate(clip_job_ids):
                    c_path, c_name, _c_mime = self.resolve_download_path(cid)
                    c_ext = c_path.suffix.lower() or ".mp4"
                    c_type = "audio" if c_ext in (".mp3", ".m4a", ".wav") else "video"
                    clip_paths.append(c_path)
                    if idx == 0:
                        first_ext = c_ext
                        first_stem = core.sanitize_filename(Path(c_name).stem, max_len=60)
                        detected_type = c_type
                    elif c_type != detected_type:
                        raise core.CosmixError(
                            "Cannot merge audio clips with video clips. Select clips of the same type.",
                            core.ErrorCode.TRIM_INVALID,
                        )
                out_ext = first_ext if detected_type == "audio" else ".mp4"
                out_name = f"{first_stem}_merged_{len(clip_paths)}clips{out_ext}"
                out_path = job_dir / out_name
                merged_path, codec_info = core.merge_media_clips(clip_paths, out_path, media_type=detected_type)
                mime_map = {
                    ".mp4": "video/mp4",
                    ".mp3": "audio/mpeg",
                    ".m4a": "audio/mp4",
                    ".wav": "audio/wav",
                }
                result = core.DownloadResult(
                    filepath=merged_path,
                    filename=merged_path.name,
                    size_bytes=merged_path.stat().st_size,
                    mime_type=mime_map.get(out_ext, "video/mp4"),
                    media_type=detected_type,
                    codec_info=codec_info,
                    duration=codec_info.get("duration"),
                )
            elif mode == "compress":
                source_job_id = params.get("source_job_id")
                if not source_job_id:
                    raise core.CosmixError("Missing source clip to compress.", core.ErrorCode.INVALID_URL)
                on_progress({"stage": "compressing", "percent": 40.0})
                src_path, src_name, _src_mime = self.resolve_download_path(source_job_id)
                out_name = f"{core.sanitize_filename(Path(src_name).stem, max_len=64)}_compressed.mp4"
                out_path = job_dir / out_name
                comp_path, codec_info = core.compress_video(
                    src_path,
                    out_path,
                    preset=params.get("compress_preset", "balanced"),
                    target_size_mb=params.get("target_size_mb"),
                )
                result = core.DownloadResult(
                    filepath=comp_path,
                    filename=comp_path.name,
                    size_bytes=comp_path.stat().st_size,
                    mime_type="video/mp4",
                    media_type="video",
                    codec_info=codec_info,
                    duration=codec_info.get("duration"),
                )
            else:
                raise core.CosmixError(f"Unsupported job mode: {mode}", core.ErrorCode.INVALID_URL)

            resolved_file = result.filepath.resolve()
            if not resolved_file.is_relative_to(job_dir) or not resolved_file.is_file():
                raise core.CosmixError("Output file could not be verified safely.", core.ErrorCode.UNKNOWN)

            public_result = {
                "filename": result.filename,
                "size_bytes": result.size_bytes,
                "size_mb": result.size_mb,
                "mime_type": result.mime_type,
                "media_type": result.media_type,
                "duration": result.duration,
                "codec_info": result.codec_info or {},
                "download_url": f"/api/jobs/{job_id}/download",
            }

            with self._lock:
                rec = self._jobs.get(job_id)
                if rec is not None:
                    rec.status = "ready"
                    rec.stage = "ready"
                    rec.percent = 100.0
                    rec.speed = None
                    rec.eta = 0
                    rec.filepath = resolved_file
                    rec.result = public_result
                    rec.updated_at = time.time()

        except core.CosmixError as exc:
            self._safe_remove_dir(job_dir)
            with self._lock:
                rec = self._jobs.get(job_id)
                if rec is not None:
                    rec.status = "error"
                    rec.stage = "error"
                    rec.speed = None
                    rec.eta = None
                    rec.error = sanitize_error_message(exc.message)
                    rec.code = exc.code.value
                    rec.retryable = exc.retryable
                    rec.updated_at = time.time()
        except Exception:
            logger.exception("Unhandled error while running job %s", job_id)
            self._safe_remove_dir(job_dir)
            with self._lock:
                rec = self._jobs.get(job_id)
                if rec is not None:
                    rec.status = "error"
                    rec.stage = "error"
                    rec.speed = None
                    rec.eta = None
                    rec.error = "An unexpected error occurred while processing media."
                    rec.code = core.ErrorCode.UNKNOWN.value
                    rec.retryable = True
                    rec.updated_at = time.time()
