"""FastAPI server for Cosmix — single-port API and zero-build static frontend."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import core
from jobs import JobManager, JobMode, JobNotFoundError, sanitize_error_message, validate_job_id

logger = logging.getLogger("cosmix.server")

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
ASSETS_DIR = BASE_DIR / "assets"

_ERROR_STATUS_MAP: dict[core.ErrorCode, int] = {
    core.ErrorCode.INVALID_URL: 400,
    core.ErrorCode.BLOCKED_HOST: 403,
    core.ErrorCode.PRIVATE: 403,
    core.ErrorCode.AGE_RESTRICTED: 403,
    core.ErrorCode.UNAVAILABLE: 404,
    core.ErrorCode.RATE_LIMITED: 429,
    core.ErrorCode.LIVE_STREAM: 409,
    core.ErrorCode.UNSUPPORTED: 422,
    core.ErrorCode.TRIM_INVALID: 400,
    core.ErrorCode.LIMIT_EXCEEDED: 413,
    core.ErrorCode.SUBTITLE_NOT_FOUND: 404,
    core.ErrorCode.FFMPEG_ERROR: 500,
    core.ErrorCode.NETWORK_ERROR: 502,
    core.ErrorCode.UNKNOWN: 500,
}

job_manager = JobManager()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    job_manager.start()
    try:
        yield
    finally:
        job_manager.shutdown()


app = FastAPI(title="Cosmix", version="1.0.0", lifespan=lifespan)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
if ASSETS_DIR.exists():
    app.mount("/assets", StaticFiles(directory=str(ASSETS_DIR)), name="assets")


# ---------------------------------------------------------------------------
# Exception Handlers
# ---------------------------------------------------------------------------


@app.exception_handler(core.CosmixError)
async def cosmix_error_handler(_request: Request, exc: core.CosmixError) -> JSONResponse:
    status_code = _ERROR_STATUS_MAP.get(exc.code, 500)
    return JSONResponse(
        status_code=status_code,
        content={
            "error": sanitize_error_message(exc.message),
            "code": exc.code.value,
            "retryable": exc.retryable,
        },
    )


@app.exception_handler(JobNotFoundError)
async def job_not_found_handler(_request: Request, _exc: JobNotFoundError) -> JSONResponse:
    return JSONResponse(
        status_code=404,
        content={
            "error": "Job not found or expired.",
            "code": core.ErrorCode.UNAVAILABLE.value,
            "retryable": False,
        },
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    if isinstance(exc, HTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": sanitize_error_message(str(exc.detail)),
                "code": core.ErrorCode.UNKNOWN.value,
                "retryable": False,
            },
        )
    logger.exception("Unhandled server exception")
    return JSONResponse(
        status_code=500,
        content={
            "error": "An unexpected server error occurred.",
            "code": core.ErrorCode.UNKNOWN.value,
            "retryable": False,
        },
    )


# ---------------------------------------------------------------------------
# Pydantic Models
# ---------------------------------------------------------------------------


class UrlRequest(BaseModel):
    url: str = Field(..., min_length=1, max_length=4096)


class CreateJobRequest(BaseModel):
    url: Optional[str] = Field(default=None, max_length=4096)
    mode: JobMode
    # Video options
    quality: int = Field(default=1080, ge=144, le=4320)
    universal_mp4: bool = True
    force_transcode_mp4: bool = False
    # Video compression options
    compress: bool = False
    compress_preset: Literal["light", "balanced", "small"] = "balanced"
    target_size_mb: Optional[float] = Field(default=None, gt=0.5, le=500)
    source_job_id: Optional[str] = None
    # Trim options (video / audio / gif)
    start_time: Optional[str | int | float] = None
    end_time: Optional[str | int | float] = None
    # Audio options
    audio_format: Literal["mp3", "m4a", "wav"] = "mp3"
    bitrate: Literal["320", "192", "128"] = "192"
    embed_thumbnail: bool = True
    # GIF options
    fps: int = Field(default=12, ge=5, le=30)
    width: int = Field(default=480, ge=160, le=960)
    max_size_mb: Optional[float] = Field(default=10.0, gt=0, le=100)
    # Frame options
    timestamp: Optional[str | int | float] = 0
    # Subtitle options
    lang: str = Field(default="en", min_length=1, max_length=32)
    as_text: bool = False
    # Merge options
    clip_job_ids: Optional[list[str]] = Field(default=None, max_length=25)


class CreateJobResponse(BaseModel):
    job_id: str
    status: Literal["queued"]


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@app.get("/")
async def index() -> FileResponse:
    index_file = STATIC_DIR / "index.html"
    if not index_file.exists():
        raise HTTPException(status_code=404, detail="Frontend assets not found.")
    return FileResponse(path=str(index_file), media_type="text/html")


@app.get("/api/health")
async def api_health() -> dict[str, Any]:
    health = await asyncio.to_thread(core.health_check)
    data = health.to_dict()
    data.update(job_manager.counts())
    import os

    env_cookies = os.environ.get("COSMIX_COOKIES_FILE", "").strip()
    data["cookies_configured"] = bool(
        (env_cookies and Path(env_cookies).is_file())
        or (BASE_DIR / "cookies.txt").is_file()
    )
    return data


@app.post("/api/parse")
async def api_parse(req: UrlRequest) -> dict[str, Any]:
    return core.parse_url(req.url).to_dict()


@app.post("/api/inspect")
async def api_inspect(req: UrlRequest) -> dict[str, Any]:
    info = await asyncio.to_thread(core.inspect_media, req.url)
    return info.to_dict()


@app.post("/api/jobs", status_code=202, response_model=CreateJobResponse)
async def api_create_job(req: CreateJobRequest) -> dict[str, str]:
    if req.mode == "merge":
        clip_ids = req.clip_job_ids or []
        if len(clip_ids) < 2:
            raise core.CosmixError("Select at least 2 clips to merge.", core.ErrorCode.TRIM_INVALID)
        validated_ids = [validate_job_id(cid) for cid in clip_ids]
        # Verify all referenced clips exist and are ready before queueing
        for cid in validated_ids:
            job_manager.resolve_download_path(cid)
        return job_manager.submit_job("merge", {"url": "", "clip_job_ids": validated_ids})

    if req.mode == "compress":
        if not req.source_job_id:
            raise core.CosmixError("Missing source video job ID.", core.ErrorCode.INVALID_URL)
        valid_src = validate_job_id(req.source_job_id)
        job_manager.resolve_download_path(valid_src)
        return job_manager.submit_job(
            "compress",
            {
                "url": "",
                "source_job_id": valid_src,
                "compress_preset": req.compress_preset,
                "target_size_mb": req.target_size_mb,
            },
        )

    if not req.url or not req.url.strip():
        raise core.CosmixError("Please provide a valid media URL.", core.ErrorCode.INVALID_URL)

    # Fail fast on invalid or SSRF-blocked URLs before queuing a worker task.
    parsed = core.parse_url(req.url)

    # Eagerly validate trim/GIF parameters so invalid inputs return 4xx immediately.
    if req.mode in ("video", "audio"):
        s = core.parse_timestamp(req.start_time)
        e = core.parse_timestamp(req.end_time)
        if s is not None and e is not None and e <= s:
            raise core.CosmixError("End time must be greater than start time.", core.ErrorCode.TRIM_INVALID)
    elif req.mode == "gif":
        # Allow untrimmed full-GIF download when both start_time and end_time are omitted
        has_trim = req.start_time not in (None, "") or req.end_time not in (None, "")
        if has_trim:
            s = core.parse_timestamp(req.start_time)
            e = core.parse_timestamp(req.end_time)
            start_val = 0.0 if s is None else s
            if e is None or e <= start_val:
                raise core.CosmixError(
                    "GIF mode requires valid start and end times (end > start).",
                    core.ErrorCode.TRIM_INVALID,
                )
            if (e - start_val) > core.MAX_GIF_DURATION_SEC:
                raise core.CosmixError(
                    f"GIF clips are capped at {int(core.MAX_GIF_DURATION_SEC)} seconds.",
                    core.ErrorCode.LIMIT_EXCEEDED,
                )
    elif req.mode == "frame":
        core.parse_timestamp(req.timestamp)

    params = req.model_dump()
    params["url"] = parsed.url
    return job_manager.submit_job(req.mode, params)


@app.get("/api/jobs/{job_id}")
async def api_get_job(job_id: str) -> dict[str, Any]:
    return job_manager.get_job(job_id)


@app.api_route("/api/jobs/{job_id}/download", methods=["GET", "HEAD"])
async def api_download_job(job_id: str, inline: bool = False) -> FileResponse:
    path, filename, mime_type = job_manager.resolve_download_path(job_id)
    disposition = "inline" if inline else "attachment"
    return FileResponse(
        path=str(path),
        media_type=mime_type,
        filename=filename if not inline else None,
        content_disposition_type=disposition,
        headers={"Accept-Ranges": "bytes"},
    )
