# Cosmix

Self-hosted universal media downloader, clip trimmer, audio extractor, GIF maker, frame grabber, and subtitle tool powered by `yt-dlp`, `FFmpeg`, `FastAPI`, and a zero-build frontend with subtle Three.js visuals.

## Quick Start (Windows)

```powershell
.\run.ps1
```

Open `http://127.0.0.1:8000` in your browser.

To also expose it over a temporary HTTPS link via Cloudflare Quick Tunnel:

```powershell
.\run.ps1 -Tunnel
```

(Requires `cloudflared` on `PATH`; otherwise `run.ps1` prints the exact command to run.)

## Docker Deployment

```bash
docker build -t cosmix .
docker run --rm -p 8000:8000 cosmix
```

The image uses `python:3.12-slim`, installs `ffmpeg`/`ffprobe`, bundles the official `deno` binary, runs as a non-root user (`cosmix`), and defines a `HEALTHCHECK` against `/api/health`.

## Running Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v -m "not live"
```
