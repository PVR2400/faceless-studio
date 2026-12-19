"""The channel's facts library: what was already made, so nothing repeats.

Each facts video belongs to a *series* (its topic, e.g. "Human body facts…")
and gets the next Part number in that series and language — like the
"Amazing Facts Part 291" style of big facts channels. The fact headlines of
earlier videos (slide titles "#N · headline") are passed to Claude so new
videos never repeat a fact, and the New Video page shows per series how many
videos and facts were already made.
"""
from __future__ import annotations

import json
import re

MAX_COVERED = 250  # headlines passed to Claude (most recent first)


def series_key(topic: str) -> str:
    """Normalised topic: case, spaces and punctuation don't make a new series."""
    import unicodedata

    # Keep letters, digits and combining marks (Telugu vowel signs); punctuation -> space.
    t = "".join(ch if ch.isalnum() or ch.isspace() or unicodedata.category(ch).startswith("M") else " "
                for ch in (topic or "").lower())
    return re.sub(r"\s+", " ", t).strip()[:200]


def fact_headlines(lesson: dict) -> list[str]:
    """'#7 · Venus spins backwards' -> 'Venus spins backwards' for every fact slide."""
    out = []
    for s in lesson.get("slides") or []:
        title = (s.get("title") or "").strip()
        if s.get("type") == "points" and title.startswith("#"):
            head = re.sub(r"^#\s*\d+\s*[·:.\-–—]?\s*", "", title).strip()
            if head:
                out.append(head)
    return out


def facts_entry(video) -> dict | None:
    """Library row for one Video (None if it isn't a facts video)."""
    if getattr(video, "kind", None) != "lesson" or not video.lesson:
        return None
    try:
        data = json.loads(video.lesson) or {}
    except Exception:
        return None
    if data.get("format") != "facts":
        return None
    created = getattr(video, "created_at", None)
    return {
        "id": video.id,
        "topic": video.topic or "",
        "series": data.get("series") or series_key(video.topic or ""),
        "part": data.get("part") or None,
        "lang": "en" if str(data.get("language") or "").startswith("en") else "te",
        "recent": bool(data.get("recent")),
        "title": video.title or "",
        "status": video.status or "",
        "facts": fact_headlines(data),
        "created_at": created.isoformat() if created else None,
    }


def summarize(entries: list[dict]) -> list[dict]:
    """Per series (and language): videos made, facts covered, next Part."""
    groups: dict[tuple[str, str], dict] = {}
    for e in entries:
        g = groups.setdefault((e["series"], e["lang"]), {
            "series": e["series"], "lang": e["lang"], "topic": e["topic"],
            "videos": 0, "facts": 0, "last_part": 0, "video_ids": [],
        })
        g["videos"] += 1
        g["facts"] += len(e["facts"])
        g["last_part"] = max(g["last_part"], int(e["part"] or 0), g["videos"])
        g["video_ids"].append(e["id"])
    out = list(groups.values())
    for g in out:
        g["next_part"] = g["last_part"] + 1
    return sorted(out, key=lambda g: -g["videos"])


def next_part(entries: list[dict], topic: str, lang: str) -> int:
    key = series_key(topic)
    parts = [int(e["part"] or 0) for e in entries if e["series"] == key and e["lang"] == lang]
    return max([len(parts)] + parts) + 1 if parts else 1


def covered_headlines(entries: list[dict], lang: str, exclude_id: int | None = None) -> list[str]:
    """Fact headlines already used on the channel in this language (newest first, de-duplicated)."""
    seen, out = set(), []
    for e in sorted(entries, key=lambda x: x["id"], reverse=True):
        if e["lang"] != lang or e["id"] == exclude_id:
            continue
        for h in e["facts"]:
            k = h.lower()
            if k not in seen:
                seen.add(k)
                out.append(h)
    return out[:MAX_COVERED]


async def channel_facts(session, channel_id: int) -> list[dict]:
    """All facts videos of a channel as library rows."""
    from sqlalchemy import select

    from app.models import Video

    rows = (await session.execute(
        select(Video).where(Video.channel_id == channel_id, Video.kind == "lesson")
    )).scalars().all()
    return [e for e in (facts_entry(v) for v in rows) if e]
