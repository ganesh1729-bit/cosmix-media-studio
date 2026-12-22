from __future__ import annotations

import ipaddress
import re
import urllib.parse
from typing import Optional

from .models import CosmixError, ErrorCode, ParsedUrl

_URL_REGEX = re.compile(r"https?://[^\s<>\"'()\[\]{}]+", re.IGNORECASE)
_BARE_DOMAIN_REGEX = re.compile(
    r"(?:www\.)?(?:youtube\.com|youtu\.be|instagram\.com|x\.com|twitter\.com|"
    r"tiktok\.com|vm\.tiktok\.com|reddit\.com|redd\.it|v\.redd\.it|"
    r"facebook\.com|fb\.watch|vimeo\.com|twitch\.tv|clips\.twitch\.tv|"
    r"soundcloud\.com|pinterest\.com|pin\.it|dailymotion\.com|bilibili\.com)"
    r"/[^\s<>\"'()\[\]{}]+",
    re.IGNORECASE,
)

# Tracking query params safe to strip across all platforms
_GLOBAL_TRACKING_PARAMS = {
    "si",
    "igsh",
    "igshid",
    "fbclid",
    "gclid",
    "mc_cid",
    "mc_eid",
    "feature",
    "pp",
    "ref_src",
    "ref_url",
    "share_id",
    "sender_device",
    "sender_web_id",
    "is_from_webapp",
}

_PLATFORM_TRACKING_PARAMS = {
    "x.com": {"s", "t"},
    "twitter.com": {"s", "t"},
}

_LOCAL_HOSTNAMES = {"localhost", "localhost.localdomain", "127.0.0.1", "::1", "0.0.0.0"}


def _extract_raw_url(raw_input: str) -> str:
    """Extract the first URL from raw input or mobile share text."""
    text = (raw_input or "").strip()
    if not text:
        raise CosmixError("Please paste a video link first.", ErrorCode.INVALID_URL)

    match = _URL_REGEX.search(text)
    if match:
        candidate = match.group(0).rstrip(".,!?;:")
        return candidate

    bare = _BARE_DOMAIN_REGEX.search(text)
    if bare:
        candidate = bare.group(0).rstrip(".,!?;:")
        return f"https://{candidate}"

    raise CosmixError(
        "No valid http:// or https:// URL found in the pasted text.",
        ErrorCode.INVALID_URL,
    )


def _validate_host(parsed: urllib.parse.ParseResult) -> str:
    """Block non-HTTP schemes and private/local network hosts (SSRF guard)."""
    if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
        raise CosmixError("Only public http:// and https:// URLs are supported.", ErrorCode.INVALID_URL)

    host = parsed.hostname.lower().rstrip(".")
    if host in _LOCAL_HOSTNAMES or host.endswith((".local", ".internal", ".localhost")):
        raise CosmixError("Local network URLs are not allowed.", ErrorCode.BLOCKED_HOST)

    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise CosmixError("Private or internal IP addresses are not allowed.", ErrorCode.BLOCKED_HOST)
    except ValueError:
        if "." not in host:
            raise CosmixError("URL must contain a valid public domain name.", ErrorCode.INVALID_URL)

    return host


def _parse_embedded_time(value: str) -> Optional[float]:
    """Parse URL time values like '85', '85s', '1m25s', or '1h2m3s'."""
    val = (value or "").strip().lower()
    if not val:
        return None
    if val.isdigit():
        return float(val)

    hms = re.fullmatch(r"(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s?)?", val)
    if hms and any(hms.groups()):
        h = int(hms.group(1) or 0)
        m = int(hms.group(2) or 0)
        s = int(hms.group(3) or 0)
        return float(h * 3600 + m * 60 + s)
    return None


def _detect_platform(host: str, path: str) -> tuple[str, str]:
    """Return (platform_display_name, content_type) immediately from domain & path."""
    clean_host = host[4:] if host.startswith("www.") else host
    if clean_host.startswith("m."):
        clean_host = clean_host[2:]
    p = path.lower()

    if clean_host in ("youtube.com", "youtu.be", "music.youtube.com"):
        if "/shorts/" in p:
            return "YouTube", "Shorts"
        if "/live/" in p:
            return "YouTube", "Live"
        if clean_host == "music.youtube.com":
            return "YouTube Music", "Audio"
        return "YouTube", "Video"

    if clean_host in ("instagram.com", "instagr.am"):
        if "/reel/" in p or "/reels/" in p:
            return "Instagram", "Reel"
        if "/stories/" in p:
            return "Instagram", "Story"
        return "Instagram", "Post"

    if clean_host in ("x.com", "twitter.com", "fxtwitter.com", "vxtwitter.com"):
        return "X (Twitter)", "Post"

    if clean_host == "tiktok.com" or clean_host.endswith(".tiktok.com"):
        return "TikTok", "Short Video"

    if clean_host in ("reddit.com", "old.reddit.com", "redd.it", "v.redd.it"):
        return "Reddit", "Post"

    if clean_host in ("facebook.com", "fb.watch", "web.facebook.com"):
        if "/reel/" in p:
            return "Facebook", "Reel"
        return "Facebook", "Video"

    if clean_host in ("twitch.tv", "clips.twitch.tv"):
        if "clips." in clean_host or "/clip/" in p:
            return "Twitch", "Clip"
        return "Twitch", "VOD"

    if clean_host in ("vimeo.com", "player.vimeo.com"):
        return "Vimeo", "Video"

    if clean_host in ("soundcloud.com", "on.soundcloud.com"):
        return "SoundCloud", "Audio"

    if clean_host in ("pinterest.com", "pin.it"):
        return "Pinterest", "Pin"

    if clean_host in ("dailymotion.com", "dai.ly"):
        return "Dailymotion", "Video"

    if clean_host in ("bilibili.com", "b23.tv"):
        return "Bilibili", "Video"

    return "Web", "Media"


def parse_url(raw_input: str) -> ParsedUrl:
    """
    Stage 1 instant URL parser:
    - Extracts URL from messy share text
    - Validates host against SSRF rules
    - Detects platform & content type in 0 ms
    - Extracts embedded start timestamp (e.g. ?t=1m25s) and playlist flag
    - Strips tracking query parameters
    """
    extracted = _extract_raw_url(raw_input)
    parsed = urllib.parse.urlparse(extracted)
    host = _validate_host(parsed)
    platform, content_type = _detect_platform(host, parsed.path)

    query_pairs = urllib.parse.parse_qsl(parsed.query, keep_blank_values=False)
    query_map = {k.lower(): v for k, v in query_pairs}

    # Detect embedded timestamp on YouTube/Vimeo/Twitch links (skip X/Twitter ?t= tracking token)
    start_time: Optional[float] = None
    clean_host = host[4:] if host.startswith("www.") else host
    if clean_host not in ("x.com", "twitter.com"):
        for key in ("t", "start"):
            if key in query_map:
                start_time = _parse_embedded_time(query_map[key])
                if start_time is not None:
                    break
        if start_time is None and parsed.fragment.lower().startswith("t="):
            start_time = _parse_embedded_time(parsed.fragment[2:])

    has_playlist = "list" in query_map or "/playlist" in parsed.path.lower()

    extra_strip = _PLATFORM_TRACKING_PARAMS.get(clean_host, set())
    cleaned_pairs = [
        (k, v)
        for k, v in query_pairs
        if not k.lower().startswith("utm_")
        and k.lower() not in _GLOBAL_TRACKING_PARAMS
        and k.lower() not in extra_strip
    ]

    cleaned_url = urllib.parse.urlunparse((
        parsed.scheme.lower(),
        parsed.netloc,
        parsed.path,
        parsed.params,
        urllib.parse.urlencode(cleaned_pairs),
        "",  # strip fragment
    ))

    return ParsedUrl(
        raw_input=raw_input,
        url=cleaned_url,
        platform=platform,
        content_type=content_type,
        start_time=start_time,
        has_playlist=has_playlist,
    )


def parse_timestamp(value: Optional[str | int | float]) -> Optional[float]:
    """Convert 'HH:MM:SS', 'MM:SS', 'SS', or numeric seconds to float seconds."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        if value < 0:
            raise CosmixError("Timestamps cannot be negative.", ErrorCode.TRIM_INVALID)
        return float(value)

    text = str(value).strip()
    if not text:
        return None

    parts = text.split(":")
    try:
        nums = [float(p) for p in parts]
    except ValueError as exc:
        raise CosmixError(
            f"Invalid timestamp '{value}'. Use SS, MM:SS, or HH:MM:SS.",
            ErrorCode.TRIM_INVALID,
        ) from exc

    if any(n < 0 for n in nums):
        raise CosmixError("Timestamps cannot be negative.", ErrorCode.TRIM_INVALID)

    if len(nums) == 1:
        return nums[0]
    if len(nums) == 2:
        return nums[0] * 60 + nums[1]
    if len(nums) == 3:
        return nums[0] * 3600 + nums[1] * 60 + nums[2]

    raise CosmixError(
        f"Invalid timestamp '{value}'. Use SS, MM:SS, or HH:MM:SS.",
        ErrorCode.TRIM_INVALID,
    )


def format_timestamp(seconds: float) -> str:
    """Format seconds as MM:SS or HH:MM:SS for UI display."""
    total = max(0, int(round(seconds)))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def sanitize_filename(name: str, max_len: int = 80) -> str:
    """Create a cross-platform Windows/Linux-safe filename stem."""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", name or "")
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ._")
    return (cleaned or "cosmix_media")[:max_len]
