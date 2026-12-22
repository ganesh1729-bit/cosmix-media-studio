from __future__ import annotations

import time
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import core
import jobs
import server


def _wait_for_terminal(client: TestClient, job_id: str, timeout: float = 5.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        resp = client.get(f"/api/jobs/{job_id}")
        assert resp.status_code == 200
        data = resp.json()
        if data["status"] in ("ready", "error"):
            return data
        time.sleep(0.05)
    raise AssertionError(f"Job {job_id} did not finish within {timeout}s")


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    manager = jobs.JobManager(base_dir=tmp_path / "temp_jobs", max_workers=2, ttl_seconds=60)
    monkeypatch.setattr(server, "job_manager", manager)
    with TestClient(server.app, raise_server_exceptions=False) as tc:
        yield tc


def test_health_endpoint(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(
        core,
        "health_check",
        lambda: core.HealthStatus(
            ok=True,
            yt_dlp_version="2026.12.12",
            ffmpeg_available=True,
            ffprobe_available=True,
            deno_available=True,
            details={"deno": "2.9.9"},
        ),
    )
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert body["deno_available"] is True
    assert body["active_jobs"] == 0
    assert body["queued_jobs"] == 0
    assert isinstance(body["cookies_configured"], bool)


def test_assets_served_and_forward_slash_path_scrubbed(client: TestClient):
    logo = client.get("/assets/logo.png")
    assert logo.status_code == 200
    assert logo.headers["content-type"].startswith("image/png")

    fav = client.get("/assets/fevicon.png")
    assert fav.status_code == 200
    assert fav.headers["content-type"].startswith("image/png")

    scrubbed = jobs.sanitize_error_message("Failed at D:/Project -cosmix/temp_jobs/abc/clip.mp4")
    assert "D:/" not in scrubbed
    assert "temp_jobs" not in scrubbed


def test_parse_endpoint_and_ssrf_block(client: TestClient):
    ok = client.post("/api/parse", json={"url": "https://youtube.com/shorts/abc123?si=track"})
    assert ok.status_code == 200
    body = ok.json()
    assert body["platform"] == "YouTube"
    assert body["content_type"] == "Shorts"
    assert "si=" not in body["url"]

    blocked = client.post("/api/parse", json={"url": "http://127.0.0.1/secret"})
    assert blocked.status_code == 403
    assert blocked.json()["code"] == core.ErrorCode.BLOCKED_HOST.value

    bad = client.post("/api/parse", json={"url": "not a url"})
    assert bad.status_code == 400
    assert bad.json()["code"] == core.ErrorCode.INVALID_URL.value


def test_inspect_endpoint(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    fake_info = core.MediaInfo(
        id="dQw4w9WgXcQ",
        url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        title="Sample Video",
        uploader="Cosmix",
        platform="YouTube",
        content_type="Video",
        duration=120.0,
        qualities=[core.QualityOption(height=1080, label="1080p", estimated_size_mb=42.3, has_h264=True)],
        chapters=[core.Chapter(title="Intro", start_time=0.0, end_time=30.0)],
        subtitles=["en"],
        auto_subtitles=["es"],
        estimated_audio_size_mb=3.2,
    )
    monkeypatch.setattr(core, "inspect_media", lambda url: fake_info)

    resp = client.post("/api/inspect", json={"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["title"] == "Sample Video"
    assert data["qualities"][0]["label"] == "1080p"
    assert data["chapters"][0]["title"] == "Intro"


def test_full_video_job_lifecycle_and_download(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    def fake_download_video(raw_input, output_dir, **kwargs):
        cb = kwargs.get("progress_callback")
        if cb:
            cb({"stage": "downloading", "percent": 50.0, "speed": 1024000, "eta": 2})
            cb({"stage": "checking_compatibility", "percent": 100.0})
        out = Path(output_dir) / "sample_clip.mp4"
        out.write_bytes(b"fake-mp4-bytes")
        return core.DownloadResult(
            filepath=out,
            filename="sample_clip.mp4",
            size_bytes=len(b"fake-mp4-bytes"),
            mime_type="video/mp4",
            media_type="video",
            codec_info={"video_codec": "h264", "audio_codec": "aac", "is_universal_mp4": True},
            duration=10.5,
        )

    monkeypatch.setattr(core, "download_video", fake_download_video)

    create = client.post(
        "/api/jobs",
        json={"url": "https://youtu.be/dQw4w9WgXcQ", "mode": "video", "quality": 1080},
    )
    assert create.status_code == 202
    created = create.json()
    assert created["status"] == "queued"
    job_id = created["job_id"]
    assert uuid.UUID(job_id).version == 4

    final = _wait_for_terminal(client, job_id)
    assert final["status"] == "ready"
    assert final["result"]["filename"] == "sample_clip.mp4"
    assert final["result"]["download_url"] == f"/api/jobs/{job_id}/download"
    assert "filepath" not in final["result"]

    # HEAD must not delete the file prematurely
    head_resp = client.head(f"/api/jobs/{job_id}/download")
    assert head_resp.status_code == 200

    dl_resp = client.get(f"/api/jobs/{job_id}/download")
    assert dl_resp.status_code == 200
    assert dl_resp.content == b"fake-mp4-bytes"
    assert dl_resp.headers["content-type"].startswith("video/mp4")


@pytest.mark.parametrize(
    ("code", "expected_status"),
    [
        (core.ErrorCode.INVALID_URL, 400),
        (core.ErrorCode.BLOCKED_HOST, 403),
        (core.ErrorCode.PRIVATE, 403),
        (core.ErrorCode.AGE_RESTRICTED, 403),
        (core.ErrorCode.UNAVAILABLE, 404),
        (core.ErrorCode.SUBTITLE_NOT_FOUND, 404),
        (core.ErrorCode.LIVE_STREAM, 409),
        (core.ErrorCode.LIMIT_EXCEEDED, 413),
        (core.ErrorCode.UNSUPPORTED, 422),
        (core.ErrorCode.RATE_LIMITED, 429),
        (core.ErrorCode.FFMPEG_ERROR, 500),
        (core.ErrorCode.NETWORK_ERROR, 502),
        (core.ErrorCode.UNKNOWN, 500),
    ],
)
def test_cosmix_error_status_mapping(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    code: core.ErrorCode,
    expected_status: int,
):
    def boom(_url):
        raise core.CosmixError("Something failed", code=code, retryable=(code == core.ErrorCode.RATE_LIMITED))

    monkeypatch.setattr(core, "inspect_media", boom)
    resp = client.post("/api/inspect", json={"url": "https://youtu.be/dQw4w9WgXcQ"})
    assert resp.status_code == expected_status
    body = resp.json()
    assert body["code"] == code.value
    assert body["error"] == "Something failed"


def test_unhandled_exception_does_not_leak_traceback_or_path(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
):
    def crash(_url):
        raise RuntimeError(r"Secret boom at D:\Project -cosmix\secret\file.py")

    monkeypatch.setattr(core, "inspect_media", crash)
    resp = client.post("/api/inspect", json={"url": "https://youtu.be/dQw4w9WgXcQ"})
    assert resp.status_code == 500
    text = resp.text
    assert "D:\\" not in text
    assert "Traceback" not in text
    assert resp.json()["code"] == core.ErrorCode.UNKNOWN.value


@pytest.mark.parametrize(
    "bad_id",
    [
        "not-a-uuid",
        "..%2F..%2Fetc%2Fpasswd",
        "12345678-1234-1234-1234-1234567890ab",  # not v4
    ],
)
def test_invalid_job_id_and_traversal_rejected(client: TestClient, bad_id: str):
    resp = client.get(f"/api/jobs/{bad_id}")
    assert resp.status_code in (400, 404)


def test_unknown_valid_uuid_returns_404(client: TestClient):
    missing = str(uuid.uuid4())
    assert client.get(f"/api/jobs/{missing}").status_code == 404
    assert client.get(f"/api/jobs/{missing}/download").status_code == 404


def test_pydantic_and_gif_validation_errors(client: TestClient):
    assert client.post("/api/jobs", json={"url": "https://youtu.be/abc", "mode": "bogus"}).status_code == 422
    assert client.post("/api/jobs", json={"url": "", "mode": "video"}).status_code == 400

    # GIF duration cap enforced eagerly when trimmed
    too_long = client.post(
        "/api/jobs",
        json={"url": "https://youtu.be/dQw4w9WgXcQ", "mode": "gif", "start_time": "00:00", "end_time": "00:45"},
    )
    assert too_long.status_code == 413
    assert too_long.json()["code"] == core.ErrorCode.LIMIT_EXCEEDED.value


def test_gif_full_download_allowed_without_trim(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    def fake_gif(raw_input, output_dir, **kwargs):
        assert kwargs.get("start_time") is None
        assert kwargs.get("end_time") is None
        out = Path(output_dir) / "full.gif"
        out.write_bytes(b"GIF89a")
        return core.DownloadResult(
            filepath=out,
            filename="full.gif",
            size_bytes=6,
            mime_type="image/gif",
            media_type="gif",
        )

    monkeypatch.setattr(core, "make_gif", fake_gif)
    resp = client.post("/api/jobs", json={"url": "https://x.com/user/status/123", "mode": "gif"})
    assert resp.status_code == 202
    done = _wait_for_terminal(client, resp.json()["job_id"])
    assert done["status"] == "ready"
    assert done["result"]["media_type"] == "gif"
    assert done["result"]["filename"] == "full.gif"


def test_compress_job_lifecycle_and_validation(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    def fake_dl(raw_input, output_dir, **kwargs):
        out = Path(output_dir) / "big.mp4"
        out.write_bytes(b"big-mp4-data")
        return core.DownloadResult(
            filepath=out,
            filename="big.mp4",
            size_bytes=12,
            mime_type="video/mp4",
            media_type="video",
        )

    def fake_compress(src_path, out_path, preset="balanced", target_size_mb=None):
        assert preset == "small"
        out_path.write_bytes(b"tiny")
        return out_path, {"video_codec": "h264", "audio_codec": "aac", "duration": 5.0, "is_universal_mp4": True}

    monkeypatch.setattr(core, "download_video", fake_dl)
    monkeypatch.setattr(core, "compress_video", fake_compress)

    src_id = client.post("/api/jobs", json={"url": "https://youtu.be/abc", "mode": "video"}).json()["job_id"]
    assert _wait_for_terminal(client, src_id)["status"] == "ready"

    assert client.post("/api/jobs", json={"mode": "compress", "source_job_id": "bad-id"}).status_code == 400
    assert client.post("/api/jobs", json={"mode": "compress"}).status_code == 400

    comp = client.post("/api/jobs", json={"mode": "compress", "source_job_id": src_id, "compress_preset": "small"})
    assert comp.status_code == 202
    done = _wait_for_terminal(client, comp.json()["job_id"])
    assert done["status"] == "ready"
    assert done["result"]["filename"].endswith("_compressed.mp4")
    assert client.get(done["result"]["download_url"]).content == b"tiny"


def test_job_error_scrubs_windows_path(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    def fail_video(*args, **kwargs):
        raise core.CosmixError(r"FFmpeg failed on D:\Project -cosmix\temp_jobs\abc\clip.mp4", core.ErrorCode.FFMPEG_ERROR)

    monkeypatch.setattr(core, "download_video", fail_video)
    create = client.post("/api/jobs", json={"url": "https://youtu.be/dQw4w9WgXcQ", "mode": "video"})
    assert create.status_code == 202
    final = _wait_for_terminal(client, create.json()["job_id"])
    assert final["status"] == "error"
    assert "D:\\" not in final["error"]
    assert final["code"] == core.ErrorCode.FFMPEG_ERROR.value


def test_root_serves_index_when_present(client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    static_dir = tmp_path / "static"
    static_dir.mkdir()
    (static_dir / "index.html").write_text("<!doctype html><title>Cosmix</title>", encoding="utf-8")
    monkeypatch.setattr(server, "STATIC_DIR", static_dir)

    resp = client.get("/")
    assert resp.status_code == 200
    assert "Cosmix" in resp.text


def test_cleanup_expired_removes_old_jobs(tmp_path: Path):
    manager = jobs.JobManager(base_dir=tmp_path / "temp_jobs", ttl_seconds=10)
    manager.start()
    try:
        job_id = str(uuid.uuid4())
        jdir = manager.base_dir / job_id
        jdir.mkdir(parents=True)
        (jdir / "old.mp4").write_bytes(b"old")
        rec = jobs.JobRecord(
            job_id=job_id,
            mode="video",
            status="ready",
            stage="ready",
            updated_at=time.time() - 30,
        )
        manager._jobs[job_id] = rec
        removed = manager.cleanup_expired()
        assert removed == 1
        assert not jdir.exists()
    finally:
        manager.shutdown()


def test_merge_job_lifecycle_and_validation(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    counter = {"n": 0}

    def fake_dl(raw_input, output_dir, **kwargs):
        counter["n"] += 1
        out = Path(output_dir) / f"clip_{counter['n']}.mp4"
        out.write_bytes(b"mp4")
        return core.DownloadResult(
            filepath=out,
            filename=out.name,
            size_bytes=3,
            mime_type="video/mp4",
            media_type="video",
        )

    def fake_merge(clip_paths, output_path, media_type="video"):
        assert len(clip_paths) == 2
        output_path.write_bytes(b"merged-mp4-bytes")
        return output_path, {"video_codec": "h264", "audio_codec": "aac", "duration": 10.0, "is_universal_mp4": True}

    monkeypatch.setattr(core, "download_video", fake_dl)
    monkeypatch.setattr(core, "merge_media_clips", fake_merge)

    c1 = client.post("/api/jobs", json={"url": "https://youtu.be/abc", "mode": "video", "start_time": "0", "end_time": "5"}).json()["job_id"]
    c2 = client.post("/api/jobs", json={"url": "https://youtu.be/abc", "mode": "video", "start_time": "5", "end_time": "10"}).json()["job_id"]
    assert _wait_for_terminal(client, c1)["status"] == "ready"
    assert _wait_for_terminal(client, c2)["status"] == "ready"

    # Reject < 2 clips and invalid UUIDs
    assert client.post("/api/jobs", json={"mode": "merge", "clip_job_ids": [c1]}).status_code == 400
    assert client.post("/api/jobs", json={"mode": "merge", "clip_job_ids": [c1, "bad-id"]}).status_code == 400

    m = client.post("/api/jobs", json={"mode": "merge", "clip_job_ids": [c1, c2]})
    assert m.status_code == 202
    mid = m.json()["job_id"]
    done = _wait_for_terminal(client, mid)
    assert done["status"] == "ready"
    assert done["result"]["media_type"] == "video"
    dl = client.get(done["result"]["download_url"])
    assert dl.status_code == 200
    assert dl.content == b"merged-mp4-bytes"
    assert "attachment" in dl.headers.get("content-disposition", "")

    inline_resp = client.get(
        done["result"]["download_url"] + "?inline=1",
        headers={"Range": "bytes=0-5"},
    )
    assert inline_resp.status_code == 206
    assert "attachment" not in inline_resp.headers.get("content-disposition", "")
    assert inline_resp.headers.get("accept-ranges") == "bytes"
    assert inline_resp.headers.get("content-range", "").startswith("bytes 0-5/")
    assert inline_resp.content == b"merged"
