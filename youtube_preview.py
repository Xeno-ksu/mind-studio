"""Small, optional YouTube previews. This path never downloads source media."""
from __future__ import annotations

import json
import time

import httpx

from processor import MediaError, _canonical_youtube_url


OEMBED_URL = "https://www.youtube.com/oembed"
MAX_RESPONSE_BYTES = 64 * 1024


def _video(raw_url: str) -> tuple[str, str]:
    if not isinstance(raw_url, str):
        raise ValueError("Use a complete YouTube video link.")
    try:
        canonical = _canonical_youtube_url(raw_url.strip())
    except MediaError as exc:
        raise ValueError("Use a single YouTube video link from youtube.com or youtu.be.") from exc
    if not canonical:
        raise ValueError("Video previews are available for YouTube links.")
    return canonical.rsplit("=", 1)[1], canonical


def _plain_text(value, maximum: int) -> str:
    if not isinstance(value, str):
        return ""
    # Metadata is text, never markup or a URL supplied by the remote response.
    return " ".join(value.split())[:maximum]


def video_preview(raw_url: str) -> dict:
    video_id, canonical = _video(raw_url)
    base = {
        "video_id": video_id,
        "url": canonical,
        "thumbnail_url": f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg",
        "title": "YouTube video",
        "channel": "",
    }
    unavailable = {
        **base,
        "ok": False,
        "message": "YouTube preview details are unavailable. You can open the video on YouTube or try importing the link.",
    }
    try:
        # The caller cannot select a host, redirect destination, request headers,
        # cookies or API credentials. Respect the host's configured transport.
        with httpx.Client(timeout=httpx.Timeout(7, connect=4), follow_redirects=False) as client:
            deadline = time.monotonic() + 10
            with client.stream("GET", OEMBED_URL, params={"url": canonical, "format": "json"},
                               headers={"Accept": "application/json", "User-Agent": "MindCut-Studio-Preview/1"}) as response:
                if response.status_code != 200:
                    return unavailable
                content_type = response.headers.get("Content-Type", "").split(";", 1)[0].lower().strip()
                if content_type not in {"application/json", "application/json+oembed"}:
                    return unavailable
                declared_size = response.headers.get("Content-Length")
                if declared_size and (not declared_size.isdecimal() or int(declared_size) > MAX_RESPONSE_BYTES):
                    return unavailable
                content = bytearray()
                for block in response.iter_bytes(chunk_size=8192):
                    if time.monotonic() > deadline or len(content) + len(block) > MAX_RESPONSE_BYTES:
                        return unavailable
                    content.extend(block)
        data = json.loads(content)
        if not isinstance(data, dict) or data.get("type") != "video":
            return unavailable
        title = _plain_text(data.get("title"), 300)
        if not title:
            return unavailable
        return {**base, "ok": True, "title": title,
                "channel": _plain_text(data.get("author_name"), 160), "message": "Preview details loaded."}
    except (httpx.HTTPError, ValueError, UnicodeError, OSError):
        return unavailable
