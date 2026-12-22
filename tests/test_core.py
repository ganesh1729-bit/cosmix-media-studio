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


@pytest.mark.live
def test_live_youtube_inspect():
    info = core.inspect_media("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    assert info.platform == "YouTube"
    assert info.title
    assert info.duration and info.duration > 100
    assert len(info.qualities) > 0
