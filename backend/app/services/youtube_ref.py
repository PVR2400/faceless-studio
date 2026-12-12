"""Best-effort YouTube reference-transcript fetching.

Uses youtube-transcript-api when available. YouTube frequently blocks
datacenter IPs, so failures raise RuntimeError with a clear message —
the UI then falls back to pasting the transcript manually.
"""
from __future__ import annotations

import asyncio
import re


def extract_video_id(url: str) -> str | None:
    url = (url or "").strip()
    patterns = [
        r"youtu\.be/([A-Za-z0-9_-]{6,})",
        r"[?&]v=([A-Za-z0-9_-]{6,})",
        r"youtube\.com/(?:shorts|embed|live)/([A-Za-z0-9_-]{6,})",
    ]
    for pat in patterns:
        m = re.search(pat, url)
        if m:
            return m.group(1)
    return None


def _fetch_sync(video_id: str) -> str:
    from youtube_transcript_api import YouTubeTranscriptApi

    api = YouTubeTranscriptApi()
    # v1.x API: api.fetch(video_id) -> transcript with .snippets
    if hasattr(api, "fetch"):
        transcript = api.fetch(video_id)
        snippets = getattr(transcript, "snippets", transcript)
        parts = []
        for s in snippets:
            text = getattr(s, "text", None)
            if text is None and isinstance(s, dict):
                text = s.get("text", "")
            if text:
                parts.append(text)
        return " ".join(parts).strip()
    # v0.x fallback
    segments = api.get_transcript(video_id)
    return " ".join(s.get("text", "") for s in segments).strip()


async def fetch_transcript(url: str) -> str:
    video_id = extract_video_id(url)
    if not video_id:
        raise ValueError("Could not find a YouTube video ID in that URL")
    try:
        text = await asyncio.to_thread(_fetch_sync, video_id)
    except Exception as e:
        raise RuntimeError(
            f"Could not fetch transcript for {video_id}: {e}. "
            "YouTube may be blocking this server — paste the transcript manually instead."
        ) from e
    if not text:
        raise RuntimeError("Transcript came back empty (captions may be disabled for this video)")
    return text
