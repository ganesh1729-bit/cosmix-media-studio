# AGENTS.md — Cosmix Engineering Contract

This file is the authoritative instruction set for AI coding agents working on **Cosmix** (`D:\Project -cosmix`). Read it completely before modifying or creating any files.

---

## 1. Environment & Shell Rules (Windows / PowerShell)

- **Workspace path contains a space:** `D:\Project -cosmix`. Always quote paths in shell commands.
- **Python interpreter (MANDATORY):** Always invoke Python and pip through the project virtual environment:
  - `.\.venv\Scripts\python.exe`
  - `.\.venv\Scripts\python.exe -m pip ...`
  - `.\.venv\Scripts\python.exe -m pytest ...`
  - `.\.venv\Scripts\python.exe -m uvicorn server:app --host 127.0.0.1 --port 8000`
- **Never** use global `python`, `py`, or `pip`—dependencies (`yt-dlp[default]`, `deno`, `fastapi`, `uvicorn[standard]`, `pytest`) are installed inside `.venv`.
- **Never** create or move source files inside `.venv/`.
- **System binaries already available:** `ffmpeg`, `ffprobe` (on system `PATH`), and `deno` (inside `.venv\Scripts`).
- **No Node.js / npm build pipeline:** Do not introduce Vite, Webpack, React, or `node_modules`. Keep `static/` zero-build (plain HTML, CSS / Tailwind CDN, and vanilla ES6 JavaScript).

---

## 2. Project Architecture & Strict Boundaries

```text
Project -cosmix/
├── core/                   # LOCKED — tested media engine (do NOT edit unless explicitly requested)
│   ├── __init__.py         # Sole public API surface for everything outside core/
│   ├── models.py           # Typed dataclasses, ErrorCode enum, CosmixError
│   ├── url_tools.py        # Stage 1 smart paste, SSRF validation, platform detection, timestamps
│   ├── ffmpeg_ops.py       # Health check, ffprobe, H.264 compat, adaptive GIF, frame extraction
│   └── media.py            # yt-dlp inspect, video/audio/GIF/frame/subtitle/thumbnail engines
├── tests/
│   ├── test_core.py        # Existing core tests (must remain green)
│   └── test_server.py      # TO BUILD: FastAPI & job-queue tests (mocking core calls)
├── jobs.py                 # TO BUILD: ThreadPoolExecutor(max_workers=2), job state, TTL cleanup
├── server.py               # TO BUILD: FastAPI routes, validation, FileResponse streaming
├── static/                 # TO BUILD: Zero-build responsive frontend served by FastAPI on /
│   ├── index.html
│   ├── styles.css
│   └── app.js
├── temp_jobs/              # Ephemeral per-job directories (gitignored, auto-cleaned)
├── pytest.ini              # TO BUILD: Register `live` marker to eliminate pytest warnings
├── Dockerfile              # PHASE 5 (only when requested): Portable Linux container
├── requirements.txt        # Keep updated if any Python dependency is added
├── AGENTS.md
└── README.md
