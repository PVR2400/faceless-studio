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


_TS_RE = re.compile(
    r"(\d+):(\d{2}):(\d{2})\.(\d{3})\s+-->\s+(\d+):(\d{2}):(\d{2})\.(\d{3})"
)


def _ts_to_seconds(h, m, s, ms) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0


def parse_vtt(content: str) -> list[dict]:
    """Parse WebVTT subtitle text into timed segments."""
    segments: list[dict] = []
    current: dict | None = None
    for line in (content or "").splitlines():
        m = _TS_RE.search(line)
        if m:
            if current and current["text"].strip():
                segments.append(current)
            start = _ts_to_seconds(*m.group(1, 2, 3, 4))
            end = _ts_to_seconds(*m.group(5, 6, 7, 8))
            current = {"text": "", "start": start, "duration": max(end - start, 0.0)}
            continue
        if current is None:
            continue
        if not line.strip():
            if current["text"].strip():
                segments.append(current)
            current = None
            continue
        clean = re.sub(r"</?[^>]+>", "", line).strip()
        if clean and clean not in current["text"]:
            current["text"] = f"{current['text']} {clean}".strip()
    if current and current["text"].strip():
        segments.append(current)
    return segments


def _fetch_via_ytdlp_sync(video_id: str) -> tuple[list[dict], str]:
    """Fallback: download subtitle files with yt-dlp and parse the VTT."""
    import glob
    import tempfile

    from yt_dlp import YoutubeDL

    url = f"https://www.youtube.com/watch?v={video_id}"
    with tempfile.TemporaryDirectory() as td:
        opts = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "writesubtitles": True,
            "writeautomaticsubs": True,
            "subtitleslangs": ["te.*", "en.*"],
            "subtitlesformat": "vtt",
            "outtmpl": f"{td}/subs",
            "socket_timeout": 30,
        }
        with YoutubeDL(opts) as ydl:
            ydl.download([url])
        files = sorted(glob.glob(f"{td}/*.vtt"))
        if not files:
            raise RuntimeError("yt-dlp downloaded no subtitle files")
        chosen = next((f for f in files if ".te" in f), files[0])
        lang = "te" if ".te" in chosen else "en"
        text = open(chosen, encoding="utf-8", errors="ignore").read()
    return parse_vtt(text), lang


async def fetch_transcript_segments(
    url: str, languages: tuple[str, ...] = ("te", "en")
) -> tuple[list[dict], str]:
    """Return (segments, language_code) for a video URL or bare video ID."""
    video_id = extract_video_id(url) or (url.strip() if re.fullmatch(r"[A-Za-z0-9_-]{6,}", url or "") else None)
    if not video_id:
        raise ValueError("Could not find a YouTube video ID in that URL")
    try:
        segments, lang = await asyncio.to_thread(_fetch_sync, video_id, languages)
    except Exception as api_err:
        try:
            segments, lang = await asyncio.to_thread(_fetch_via_ytdlp_sync, video_id)
        except Exception:
            raise RuntimeError(
                f"Could not fetch transcript for {video_id}: {api_err}. "
                "YouTube may be blocking this server — paste the transcript manually instead."
            ) from api_err
    segments = [s for s in segments if s["text"].strip()]
    if not segments:
        raise RuntimeError("Transcript came back empty (captions may be disabled for this video)")
    return segments, lang


async def fetch_transcript(url: str) -> str:
    segments, _lang = await fetch_transcript_segments(url)
    return " ".join(s["text"] for s in segments).strip()
