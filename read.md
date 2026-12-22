
---

### 2. `README.md`
Save this at `D:\Project -cosmix\README.md`.

```markdown
# Cosmix

A clean, self-hosted universal media downloader, clip trimmer, audio extractor, GIF maker, and frame/subtitle tool powered by **Python**, **yt-dlp**, **FFmpeg**, and **FastAPI**.

Paste a link from YouTube, Instagram, X (Twitter), Reddit, TikTok, Vimeo, Twitch, SoundCloud, or 1,000+ other sites—Cosmix automatically detects the platform, previews available resolutions with estimated file sizes, and lets you download only what you need.

---

## Features

- **Smart Paste & Auto Platform Detection:** Paste messy mobile share text (e.g., `"Check this out https://instagram.com/reel/...?igsh=..."`)—Cosmix extracts the link, strips tracking parameters, and detects the platform and content type automatically (`YouTube Shorts`, `Instagram Reel`, `X Post`, etc.).
- **Inspect Before Downloading:** View title, uploader, duration, thumbnail, available resolutions with estimated file sizes (`1080p · ~42 MB`), and video chapters before downloading a single byte.
- **Phone & WhatsApp-Ready MP4:** Prefers native H.264 (`avc1`) + AAC (`m4a`) streams so downloaded videos play reliably on WhatsApp, iOS, Telegram, and Windows without slow re-encoding, with an optional max-quality or force-compatibility mode.
- **Precision Clip Trimming & 1-Click Chapters:** Download only the exact `MM:SS` slice you want (auto-detecting embedded `?t=` timestamps and clickable YouTube chapters).
- **Audio Extraction:** Export clean `MP3`, `M4A`, or `WAV` tracks with embedded cover art and metadata.
- **Palette-Optimized GIF Maker:** Convert trimmed clips (up to 20s) into crisp GIFs using FFmpeg's two-pass `palettegen`/`paletteuse` pipeline, with adaptive sizing to stay under Discord/WhatsApp limits (`<= 10 MB`).
- **Exact Frame Grabber:** Save a lossless `.png` screenshot from any exact timestamp in a video.
- **Subtitles & Plain-Text Transcripts:** Export manual or auto-generated captions as `.srt` or clean, deduplicated `.txt` transcripts.
- **1-Click HD Thumbnail Saver:** Grab the full-resolution cover image directly from the preview card.
- **Built-In Guardrails:** Blocks private/local network SSRF targets, active infinite livestreams, and overly long untrimmed downloads, while capping concurrent jobs to keep host CPU and disk usage safe.

---

## Architecture & Request Pipeline

Cosmix separates media processing from the web layer so it runs effortlessly on a personal laptop today and deploys cleanly to a Linux VPS or Docker container later.

```text
[Browser UI (static/)]
   │
   ├─ 1. POST /api/parse   (0 ms) ────────► core.parse_url (platform badge + clean URL)
   ├─ 2. POST /api/inspect        ────────► core.inspect_media (title, sizes, chapters, subs)
   ├─ 3. POST /api/jobs           ────────► jobs.py (ThreadPoolExecutor, max 2 workers)
   ├─ 4. GET  /api/jobs/{id} (1s poll) ◄── yt-dlp progress hook + FFmpeg stage updates
   └─ 5. GET  /api/jobs/{id}/download ◄─── FileResponse stream (auto-cleaned via 30m TTL)
