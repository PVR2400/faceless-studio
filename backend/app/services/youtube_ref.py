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


def _seg_dict(s) -> dict:
    if isinstance(s, dict):
        return {
            "text": s.get("text", ""),
            "start": float(s.get("start", 0)),
            "duration": float(s.get("duration", 0)),
        }
    return {
        "text": getattr(s, "text", ""),
        "start": float(getattr(s, "start", 0)),
        "duration": float(getattr(s, "duration", 0)),
    }


def _fetch_sync(video_id: str, languages: tuple[str, ...]) -> tuple[list[dict], str]:
    from youtube_transcript_api import YouTubeTranscriptApi

    api = YouTubeTranscriptApi()
    last_err: Exception | None = None
    for lang in languages:
        try:
            # v1.x API: api.fetch(video_id, languages=[...])
            if hasattr(api, "fetch"):
                t = api.fetch(video_id, languages=[lang])
                snippets = getattr(t, "snippets", t)
                return [_seg_dict(s) for s in snippets], lang
            segments = api.get_transcript(video_id, languages=[lang])
            return [_seg_dict(s) for s in segments], lang
        except Exception as e:  # try next language
            last_err = e
            continue
    raise RuntimeError(str(last_err)[:300] if last_err else "no transcript found")


async def fetch_transcript_segments(
    url: str, languages: tuple[str, ...] = ("te", "en")
) -> tuple[list[dict], str]:
    """Return (segments, language_code) for a video URL or bare video ID."""
    video_id = extract_video_id(url) or (url.strip() if re.fullmatch(r"[A-Za-z0-9_-]{6,}", url or "") else None)
    if not video_id:
        raise ValueError("Could not find a YouTube video ID in that URL")
    try:
        segments, lang = await asyncio.to_thread(_fetch_sync, video_id, languages)
    except Exception as e:
        raise RuntimeError(
            f"Could not fetch transcript for {video_id}: {e}. "
            "YouTube may be blocking this server — paste the transcript manually instead."
        ) from e
    segments = [s for s in segments if s["text"].strip()]
    if not segments:
        raise RuntimeError("Transcript came back empty (captions may be disabled for this video)")
    return segments, lang


async def fetch_transcript(url: str) -> str:
    segments, _lang = await fetch_transcript_segments(url)
    return " ".join(s["text"] for s in segments).strip()
