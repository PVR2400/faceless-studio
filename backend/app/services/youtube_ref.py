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


_SITE_TS_RE = re.compile(r"^(\d{1,2}):(\d{2})(?::(\d{2}))?$")


def _site_ts_to_seconds(token: str) -> float | None:
    m = _SITE_TS_RE.match(token.strip())
    if not m:
        return None
    a, b, c = m.group(1), m.group(2), m.group(3)
    if c is None:  # m:ss
        return int(a) * 60 + int(b)
    return int(a) * 3600 + int(b) * 60 + int(c)  # h:mm:ss


def parse_transcript_site_html(html: str) -> list[dict]:
    """Parse youtubetotranscript.com-style pages: timestamp token followed by text."""
    from html.parser import HTMLParser

    texts: list[str] = []

    class _Collector(HTMLParser):
        def handle_data(self, data):
            t = data.strip()
            if t:
                texts.append(t)

    parser = _Collector(convert_charrefs=True)
    parser.feed(html or "")

    segments: list[dict] = []
    current: dict | None = None
    for tok in texts:
        ts = _site_ts_to_seconds(tok)
        if ts is not None:
            if current and current["text"].strip():
                segments.append(current)
            current = {"text": "", "start": ts, "duration": 0.0}
            continue
        if current is not None:
            current["text"] = f"{current['text']} {tok}".strip()
    if current and current["text"].strip():
        segments.append(current)
    # Fill durations from successive starts
    for i, seg in enumerate(segments):
        nxt = segments[i + 1]["start"] if i + 1 < len(segments) else seg["start"] + 5
        seg["duration"] = max(nxt - seg["start"], 0.0)
    return [s for s in segments if s["text"].strip()]


def _fetch_via_transcript_site_sync(video_id: str) -> tuple[list[dict], str]:
    """Fallback: fetch captions via youtubetotranscript.com (its server fetches YouTube)."""
    import httpx as _httpx

    url = f"https://youtubetotranscript.com/transcript?v={video_id}"
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
        )
    }
    with _httpx.Client(timeout=90, follow_redirects=True, headers=headers) as client:
        resp = client.get(url)
    if resp.status_code != 200 or "Just a moment" in resp.text[:2000]:
        raise RuntimeError(f"transcript site blocked us (HTTP {resp.status_code})")
    segments = parse_transcript_site_html(resp.text)
    if not segments:
        raise RuntimeError("transcript site returned no transcript lines")
    return segments, "te"


def _fetch_via_transcript_api_sync(
    video_id: str, _transport=None
) -> tuple[list[dict], str]:
    """transcriptapi.com API (Bearer key) — reliable from datacenter IPs.

    GET https://transcriptapi.com/api/v2/youtube/transcript?video_url=<id>&format=json
    -> {language, transcript: [{text, start, duration}, ...]}
    Free tier: 100 requests, no card (https://transcriptapi.com).
    """
    import httpx as _httpx

    from ..config import settings

    key = settings.YOUTUBE_TRANSCRIPT_API_KEY.strip()
    if not key:
        raise RuntimeError("YOUTUBE_TRANSCRIPT_API_KEY is not set")
    with _httpx.Client(timeout=90, transport=_transport) as client:
        resp = client.get(
            "https://transcriptapi.com/api/v2/youtube/transcript",
            params={"video_url": video_id, "format": "json"},
            headers={"Authorization": f"Bearer {key}"},
        )
    if resp.status_code != 200:
        raise RuntimeError(
            f"transcriptapi failed ({resp.status_code}): {resp.text[:200]}"
        )
    data = resp.json()
    segments = [_seg_dict(s) for s in (data.get("transcript") or [])]
    if not segments:
        raise RuntimeError("transcriptapi returned no transcript segments")
    return segments, str(data.get("language") or "te")


async def fetch_transcript_segments(
    url: str, languages: tuple[str, ...] = ("te", "en")
) -> tuple[list[dict], str]:
    """Return (segments, language_code) for a video URL or bare video ID."""
    video_id = extract_video_id(url) or (url.strip() if re.fullmatch(r"[A-Za-z0-9_-]{6,}", url or "") else None)
    if not video_id:
        raise ValueError("Could not find a YouTube video ID in that URL")
    # Preferred: paid/free transcriptapi.com key (works from datacenter IPs)
    from ..config import settings as _settings

    key_error: str | None = None
    if _settings.YOUTUBE_TRANSCRIPT_API_KEY.strip():
        try:
            segments, lang = await asyncio.to_thread(
                _fetch_via_transcript_api_sync, video_id
            )
            segments = [s for s in segments if s["text"].strip()]
            if segments:
                return segments, lang
        except Exception as e:
            key_error = str(e)[:220]
            # fall through to free fetchers

    try:
        segments, lang = await asyncio.to_thread(_fetch_sync, video_id, languages)
    except Exception as api_err:
        segments, lang = None, None
        for fetcher in (_fetch_via_ytdlp_sync, _fetch_via_transcript_site_sync):
            try:
                segments, lang = await asyncio.to_thread(fetcher, video_id)
                break
            except Exception:
                continue
        if not segments:
            detail = key_error or str(api_err)[:220]
            raise RuntimeError(
                f"Could not fetch transcript for {video_id}: {detail}. "
                "Paste the transcript manually instead."
            ) from api_err
    segments = [s for s in segments if s["text"].strip()]
    if not segments:
        raise RuntimeError("Transcript came back empty (captions may be disabled for this video)")
    return segments, lang


async def fetch_transcript(url: str) -> str:
    segments, _lang = await fetch_transcript_segments(url)
    return " ".join(s["text"] for s in segments).strip()
