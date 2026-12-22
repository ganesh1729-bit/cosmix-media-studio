from __future__ import annotations

import pytest

import core
from core.media import map_download_error, strip_srt_to_text


def test_smart_paste_extracts_instagram_reel_and_strips_tracking():
    raw = "Bro watch this 😂 https://www.instagram.com/reel/Cx12345abc/?igsh=MzRlODBiNWFlZA==&utm_source=ig_web!"
    parsed = core.parse_url(raw)
    assert parsed.platform == "Instagram"
    assert parsed.content_type == "Reel"
    assert parsed.url == "https://www.instagram.com/reel/Cx12345abc/"


def test_youtube_shorts_and_timestamp_parsing():
    short = core.parse_url("https://youtube.com/shorts/abc123XYZ?si=track123")
    assert short.platform == "YouTube"
    assert short.content_type == "Shorts"
    assert "si=" not in short.url

    timed = core.parse_url("youtu.be/dQw4w9WgXcQ?t=1m25s&list=PL12345")
    assert timed.platform == "YouTube"
    assert timed.start_time == 85.0
    assert timed.has_playlist is True


def test_other_platforms_auto_detected():
    assert core.parse_url("https://x.com/user/status/123?s=20&t=abc").platform == "X (Twitter)"
    assert core.parse_url("https://www.reddit.com/r/python/comments/abc/title/").platform == "Reddit"
    assert core.parse_url("https://vm.tiktok.com/ZM8abc123/").platform == "TikTok"
    assert core.parse_url("https://www.snapchat.com/spotlight/W7_EDlXWTBiXAEEniNoMPwAAY").platform == "Snapchat"
    assert core.parse_url("snapchat.com/spotlight/abc").content_type == "Spotlight"
    assert core.parse_url("https://www.threads.net/@user/post/123").platform == "Threads"
    assert core.parse_url("https://bsky.app/profile/user/post/abc").platform == "Bluesky"
    assert core.parse_url("https://streamable.com/abc123").platform == "Streamable"
    assert core.parse_url("https://kick.com/user/clips/clip_123").platform == "Kick"
    assert core.parse_url("https://rumble.com/v123-title.html").platform == "Rumble"
    assert core.parse_url("https://example.com/video.mp4").platform == "Web"


@pytest.mark.parametrize(
    "bad_url",
    [
        "",
        "not a link at all",
        "ftp://example.com/file.mp4",
        "http://localhost:8000/secret",
        "http://127.0.0.1/admin",
        "http://192.168.1.1/router",
        "http://10.0.0.5/internal",
    ],
)
def test_ssrf_and_invalid_urls_rejected(bad_url: str):
    with pytest.raises(core.CosmixError):
        core.parse_url(bad_url)


def test_timestamp_parser_and_formatter():
    assert core.parse_timestamp("00:01:30") == 90.0
    assert core.parse_timestamp("02:15") == 135.0
    assert core.parse_timestamp("45") == 45.0
    assert core.parse_timestamp(12.5) == 12.5
    assert core.format_timestamp(90) == "01:30"
    assert core.format_timestamp(3665) == "01:01:05"

    with pytest.raises(core.CosmixError) as exc:
        core.parse_timestamp("bad:time")
    assert exc.value.code == core.ErrorCode.TRIM_INVALID


def test_gif_duration_guardrail(tmp_path):
    with pytest.raises(core.CosmixError) as exc:
        core.make_gif("https://youtu.be/dQw4w9WgXcQ", tmp_path, start_time="00:00", end_time="00:45")
    assert exc.value.code == core.ErrorCode.LIMIT_EXCEEDED


def test_error_mapping():
    err = map_download_error(Exception("ERROR: Private video. Sign in if you've been granted access"))
    assert err.code == core.ErrorCode.PRIVATE
    assert err.retryable is False

    rate = map_download_error(Exception("HTTP Error 429: Too Many Requests"))
    assert rate.code == core.ErrorCode.RATE_LIMITED
    assert rate.retryable is True


def test_strip_srt_to_text():
    sample = (
        "1\n00:00:01,000 --> 00:00:03,000\n<i>Hello world</i>\n\n"
        "2\n00:00:03,000 --> 00:00:05,000\nHello world\n\n"
        "3\n00:00:05,000 --> 00:00:07,000\nWelcome to Cosmix.\n"
    )
    assert strip_srt_to_text(sample) == "Hello world\nWelcome to Cosmix."


def test_health_check_runs():
    status = core.health_check()
    assert status.yt_dlp_version is not None
    assert isinstance(status.to_dict(), dict)


@pytest.mark.parametrize("bad_ts", ["inf", "nan", "-1", float("inf"), float("nan"), True])
def test_non_finite_and_invalid_timestamps_rejected(bad_ts):
    with pytest.raises(core.CosmixError) as exc:
        core.parse_timestamp(bad_ts)
    assert exc.value.code == core.ErrorCode.TRIM_INVALID


def test_probe_media_handles_na_duration(monkeypatch, tmp_path):
    dummy = tmp_path / "clip.mp4"
    dummy.write_bytes(b"00")

    class _Proc:
        stdout = '{"streams": [{"codec_type": "video", "codec_name": "h264", "width": 640, "height": 360}], "format": {"duration": "N/A"}}'

    monkeypatch.setattr("core.ffmpeg_ops.shutil.which", lambda name: "/usr/bin/ffprobe")
    monkeypatch.setattr("core.ffmpeg_ops.subprocess.run", lambda *a, **kw: _Proc())

    info = core.probe_media(dummy)
    assert info["video_codec"] == "h264"
    assert info["duration"] is None
    assert info["is_universal_mp4"] is True


def test_resolve_output_file_ignores_partial_files(tmp_path):
    from core.media import _resolve_output_file

    final = tmp_path / "video.mp4"
    final.write_bytes(b"ok")
    part = tmp_path / "video.mp4.part"
    part.write_bytes(b"partial")
    resolved = _resolve_output_file(None, tmp_path, preferred_ext=".mp4")
    assert resolved == final


def test_bot_check_curly_apostrophe_mapped_to_rate_limited():
    err = map_download_error(Exception("ERROR: [youtube] abc: Sign in to confirm you\u2019re not a bot."))
    assert err.code == core.ErrorCode.RATE_LIMITED
    assert err.retryable is True
    assert "cookies.txt" in err.message

    reddit_err = map_download_error(
        Exception("ERROR: [Reddit] 1yqxm1s: Account authentication is required. Use --cookies-from-browser or --cookies")
    )
    assert reddit_err.code == core.ErrorCode.PRIVATE
    assert reddit_err.retryable is False
    assert "Reddit" in reddit_err.message
    assert "YouTube" not in reddit_err.message


def test_regex_bare_subdomains_boundaries_and_smart_quotes():
    m = core.parse_url("Check m.youtube.com/watch?v=abc123\u201d")
    assert m.platform == "YouTube"
    assert m.url == "https://m.youtube.com/watch?v=abc123"

    music = core.parse_url("music.youtube.com/watch?v=xyz")
    assert music.platform == "YouTube Music"

    with pytest.raises(core.CosmixError):
        core.parse_url("notyoutube.com/watch?v=abc123")


def test_sanitize_filename_windows_reserved():
    assert core.sanitize_filename("CON") == "_CON"
    assert core.sanitize_filename("nul.txt") == "_nul.txt"


def test_clean_media_title_strips_urls_and_uploader_prefix():
    assert core.clean_media_title("k - https://t.co/PkWmdyxdZA", uploader="k", fallback="X GIF") == "X GIF"
    assert core.clean_media_title("k - Best cat reaction https://t.co/abc123", uploader="k", fallback="X GIF") == "Best cat reaction"
    assert core.clean_media_title("Introducing OpenAI Voyager", uploader="OpenAI") == "Introducing OpenAI Voyager"
    assert core.clean_media_title("https___t.co_PkWmdyxdZA", fallback="X Video") == "X Video"
    assert core.clean_media_title("Why girls why ???", uploader="user") == "Why girls why"


def test_strip_vtt_and_html_entities():
    vtt = (
        "WEBVTT\n"
        "Kind: captions\n"
        "Language: en\n\n"
        "00:00:01.000 --> 00:00:02.000 align:start position:0%\n"
        "<i>Tom &amp; Jerry&#39;s</i> {\\an8}show\n\n"
        "00:00:02.000 --> 00:00:03.000\n"
        "Tom & Jerry's show\n"
    )
    assert strip_srt_to_text(vtt) == "Tom & Jerry's show"


def test_download_subtitles_rejects_bad_lang(tmp_path):
    with pytest.raises(core.CosmixError) as exc:
        core.download_subtitles("https://youtu.be/dQw4w9WgXcQ", tmp_path, lang="../../bad")
    assert exc.value.code == core.ErrorCode.INVALID_URL


def test_inspect_media_cache_hits(monkeypatch):
    core.clear_inspect_cache()
    calls = {"n": 0}

    class _FakeYDL:
        def __init__(self, _opts):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

        def extract_info(self, url, download=False):
            calls["n"] += 1
            return {
                "id": "abc123",
                "title": "Cached Clip",
                "uploader": "Cosmix",
                "extractor_key": "Youtube",
                "duration": 42,
                "formats": [{"vcodec": "avc1.42001E", "acodec": "mp4a.40.2", "height": 720, "filesize": 1000000}],
            }

    monkeypatch.setattr("core.media.YoutubeDL", _FakeYDL)
    first = core.inspect_media("https://www.youtube.com/watch?v=abc123&si=track")
    second = core.inspect_media("https://www.youtube.com/watch?v=abc123")
    assert calls["n"] == 1
    assert first.title == second.title == "Cached Clip"
    core.clear_inspect_cache()


def test_merge_media_clips_real_ffmpeg(tmp_path):
    import shutil
    import subprocess

    with pytest.raises(core.CosmixError) as exc:
        core.merge_media_clips([tmp_path / "only.mp4"], tmp_path / "out.mp4")
    assert exc.value.code == core.ErrorCode.TRIM_INVALID

    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg unavailable")

    clip1 = tmp_path / "c1.mp4"
    clip2 = tmp_path / "c2.mp4"
    for target, color in ((clip1, "blue"), (clip2, "green")):
        subprocess.run(
            [
                "ffmpeg", "-y",
                "-f", "lavfi", "-i", f"color=c={color}:s=160x120:d=1",
                "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
                "-t", "1",
                "-c:v", "libx264", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-shortest",
                str(target),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    out_path = tmp_path / "merged.mp4"
    merged, info = core.merge_media_clips([clip1, clip2], out_path, media_type="video")
    assert merged.exists()
    assert merged.stat().st_size > 0
    assert info.get("duration") and info["duration"] >= 1.8

    # Repeated / overlapping same clip must also merge cleanly to 2x duration
    dup_out = tmp_path / "merged_dup.mp4"
    dup_merged, dup_info = core.merge_media_clips([clip1, clip1], dup_out, media_type="video")
    assert dup_merged.exists()
    assert dup_info.get("duration") and dup_info["duration"] >= 1.8


def test_gif_url_and_twitter_silent_gif_detection(monkeypatch):
    assert core.parse_url("https://media.giphy.com/media/abc/giphy.gif").content_type == "GIF"
    assert core.parse_url("https://tenor.com/view/cat-gif-123").content_type == "GIF"
    assert core.parse_url("https://example.com/reaction.gif").content_type == "GIF"

    core.clear_inspect_cache()

    class _FakeYDL:
        def __init__(self, _opts):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

        def extract_info(self, url, download=False):
            return {
                "id": "tw123",
                "title": "Cute cat GIF",
                "uploader": "user",
                "extractor_key": "Twitter",
                "duration": None,
                "formats": [{"ext": "mp4", "acodec": "none", "url": "https://video.twimg.com/tweet_video/abc.mp4"}],
            }

    monkeypatch.setattr("core.media.YoutubeDL", _FakeYDL)
    info = core.inspect_media("https://x.com/user/status/999999")
    assert info.is_gif is True
    assert info.content_type == "GIF"
    assert len(info.qualities) == 1
    assert info.qualities[0].label == "Original"

    class _NormalXVideoYDL:
        def __init__(self, _opts):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

        def extract_info(self, url, download=False):
            return {
                "id": "tw456",
                "title": "Normal short video",
                "uploader": "user",
                "extractor_key": "Twitter",
                "duration": 12.0,
                "formats": [{"ext": "mp4", "url": "https://video.twimg.com/ext_tw_video/456/pu/vid/abc.mp4"}],
            }

    monkeypatch.setattr("core.media.YoutubeDL", _NormalXVideoYDL)
    vid_info = core.inspect_media("https://x.com/user/status/456")
    assert vid_info.is_gif is False
    assert vid_info.content_type == "Post"
    core.clear_inspect_cache()


def test_make_gif_direct_gif_url(monkeypatch, tmp_path):
    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

        def read(self):
            return b"GIF89a-fake-bytes"

    monkeypatch.setattr("core.media.urllib.request.urlopen", lambda *a, **kw: _Resp())
    res = core.make_gif("https://example.com/cat_dance.gif", tmp_path)
    assert res.media_type == "gif"
    assert res.mime_type == "image/gif"
    assert res.filename == "cat_dance.gif"
    assert res.filepath.read_bytes() == b"GIF89a-fake-bytes"


def test_compress_video_real_ffmpeg(tmp_path):
    import shutil
    import subprocess

    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg unavailable")

    src = tmp_path / "src.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", "testsrc=size=320x240:rate=24:duration=2",
            "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
            "-t", "2",
            "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-shortest",
            str(src),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    out_crf = tmp_path / "comp_crf.mp4"
    res, info = core.compress_video(src, out_crf, preset="small")
    assert res.exists() and res.stat().st_size > 0
    assert info["video_codec"] == "h264"

    out_target = tmp_path / "comp_target.mp4"
    res2, info2 = core.compress_video(src, out_target, target_size_mb=1.0)
    assert res2.exists() and res2.stat().st_size > 0
    assert info2["is_universal_mp4"] is True


@pytest.mark.live
def test_live_youtube_inspect():
    info = core.inspect_media("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    assert info.platform == "YouTube"
    assert info.title
    assert info.duration and info.duration > 100
    assert len(info.qualities) > 0
