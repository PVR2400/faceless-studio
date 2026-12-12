"""Clone-style analysis for a YouTube reference video.

Combines: yt-dlp metadata (title/channel/duration/thumbnail), timed
transcript (pacing/structure stats), and Claude Vision on the thumbnail
(visual style). Returns suggestions the UI uses to prefill channel creation.
Everything is best-effort — transcript/thumbnail failures degrade gracefully.
"""
from __future__ import annotations

import asyncio
import base64
import re
import statistics

import httpx

from .claude_client import analyze_style_image
from .youtube_ref import extract_video_id, fetch_transcript_segments

LANG_MAP = {"te": "te-IN", "en": "en-IN", "hi": "hi-IN"}
_NEWSY = ("bank", "stock", "market", "finance", "crisis", "business", "money", "war", "news", "scam", "rich", "invest")


def _extract_info_sync(url: str) -> dict:
    from yt_dlp import YoutubeDL

    opts = {"quiet": True, "no_warnings": True, "skip_download": True, "socket_timeout": 30}
    with YoutubeDL(opts) as ydl:
        return ydl.extract_info(url, download=False) or {}


async def _fetch_oembed(video_id: str) -> dict:
    """Fallback metadata via YouTube oEmbed (title + author) when yt-dlp is blocked."""
    url = f"https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={video_id}&format=json"
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
        resp = await client.get(url)
        if resp.status_code != 200:
            return {}
        data = resp.json()
        return {"title": data.get("title", ""), "channel": data.get("author_name", "")}


def detect_language(title: str, description: str, code_hint: str | None) -> str:
    """Map to a UI language: explicit code first, then title/description script."""
    if code_hint:
        mapped = LANG_MAP.get(code_hint[:2].lower())
        if mapped:
            return mapped
    blob = f"{title} {description}"
    if re.search(r"[ఀ-౿]", blob):
        return "te-IN"
    if re.search(r"[ऀ-ॿ]", blob):
        return "hi-IN"
    return "en-IN"


def compute_stats(segments: list[dict], duration: float | None) -> dict:
    texts = [s["text"] for s in segments]
    full = " ".join(texts)
    words = full.split()
    if segments:
        span = (segments[-1]["start"] + segments[-1]["duration"]) - segments[0]["start"]
    else:
        span = duration or 0
    span = span or duration or 0
    sentences = [s for s in re.split(r"[.!?।]+", full) if s.strip()]
    sent_lens = sorted(len(s.split()) for s in sentences)
    hook = " ".join(s["text"] for s in segments if s["start"] < 20)[:400]
    return {
        "word_count": len(words),
        "duration_seconds": round(span) if span else None,
        "wpm": round(len(words) / span * 60) if (span and words) else None,
        "sentence_count": len(sentences),
        "median_sentence_words": sent_lens[len(sent_lens) // 2] if sent_lens else None,
        "question_count": full.count("?"),
        "hook_text": hook.strip(),
    }


def suggest_voice(title: str, description: str, language: str, wpm: int | None) -> dict:
    blob = f"{title} {description}".lower()
    pace = 0.92 if (wpm or 120) < 115 else 1.08 if (wpm or 120) > 145 else 1.0
    if any(k in blob for k in _NEWSY):
        model, voice = "bulbul:v4-flash", "anand_hi_documentary"
        style = "documentary/news narration"
    elif language == "te-IN":
        model, voice = "bulbul:v4-flash", "tarun_te_narration"
        style = "Telugu narration"
    else:
        model, voice = "bulbul:v4-flash", "shubh_en_narration"
        style = "narration"
    return {"tts_model": model, "voice_id": voice, "tts_pace": pace, "detected_style": style}


async def analyze_youtube_url(url: str) -> dict:
    video_id = extract_video_id(url)
    if not video_id:
        raise ValueError("Could not find a YouTube video ID in that URL")
    watch_url = f"https://www.youtube.com/watch?v={video_id}"

    info: dict = {}
    try:
        info = await asyncio.to_thread(_extract_info_sync, watch_url)
    except Exception:
        info = {}
    if not info.get("title"):
        try:
            info = {**info, **await _fetch_oembed(video_id)}
        except Exception:
            pass

    warnings: list[str] = []
    try:
        segments, lang_used = await fetch_transcript_segments(video_id)
    except Exception as e:
        # Partial analysis: metadata + thumbnail style still succeed;
        # the wizard lets the user paste the transcript manually.
        segments, lang_used = [], None
        warnings.append(
            "Transcript unavailable (YouTube is blocking server fetches). "
            "Paste the transcript in the next step, or leave it blank — "
            "voice/visual suggestions still apply."
        )
    duration = info.get("duration") or (
        (segments[-1]["start"] + segments[-1]["duration"]) if segments else None
    )
    stats = compute_stats(segments, duration)
    title = info.get("title") or ""
    channel_name = info.get("channel") or info.get("uploader") or ""
    description = info.get("description") or ""
    language = detect_language(title, description, info.get("language") or lang_used)

    thumb_b64, thumb_mime, style_desc = "", "image/jpeg", ""
    thumb_candidates = [
        u
        for u in (
            info.get("thumbnail") or "",
            f"https://i.ytimg.com/vi/{video_id}/maxresdefault.jpg",
            f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg",
        )
        if u
    ]
    thumb_url = thumb_candidates[0] if thumb_candidates else ""
    try:
        async with httpx.AsyncClient(timeout=60, follow_redirects=True) as client:
            for cand in thumb_candidates:
                resp = await client.get(cand)
                if resp.status_code == 200 and resp.content and len(resp.content) > 8000:
                    thumb_url = cand
                    thumb_mime = resp.headers.get("content-type", "image/jpeg").split(";")[0]
                    thumb_b64 = base64.b64encode(resp.content).decode()
                    try:
                        style_desc = await analyze_style_image(resp.content, thumb_mime)
                    except Exception:
                        style_desc = ""
                    break
    except Exception:
        pass

    suggestion = suggest_voice(title, description, language, stats["wpm"])
    transcript = " ".join(s["text"] for s in segments)
    pace_bits = []
    if stats["wpm"]:
        pace_bits.append(f"~{stats['wpm']} words/min")
    if stats["median_sentence_words"]:
        pace_bits.append(f"median {stats['median_sentence_words']}-word sentences")
    style_prompt = (
        f"Reference channel '{channel_name}': {suggestion['detected_style']} style"
        + (f", {', '.join(pace_bits)}" if pace_bits else "")
        + ". Hook-first opening with rapid concrete facts, no greeting. "
        "Match structure and tone of the reference transcript; never copy its content."
    ).strip()

    return {
        "video_id": video_id,
        "url": watch_url,
        "title": title,
        "channel_name": channel_name,
        "duration_seconds": int(duration) if duration else None,
        "view_count": info.get("view_count"),
        "language": language,
        "thumbnail_base64": thumb_b64,
        "thumbnail_mime": thumb_mime,
        "thumbnail_url": thumb_url,
        "style_image_desc": style_desc,
        "transcript": transcript[:30000],
        "stats": stats,
        "suggestion": suggestion,
        "style_prompt_draft": style_prompt,
        "warnings": warnings,
    }
