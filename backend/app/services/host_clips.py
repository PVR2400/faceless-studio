"""The creator's own recorded clips ("host clips") placed into facts videos.

A channel keeps a small library of short videos the creator recorded once:
  intro  — greeting + "today's facts" opener (start of the video)
  engage — "comment your answer", "share this with a friend"… (between facts)
  outro  — subscribe note + see-you-next-time (end of the video)
Each clip is tagged with its language ("te" = Telugu / Telugu-English,
"en" = English) so the Telugu and English versions of the channel stay apart.

Stored on channels.host_clips as JSON: [{id, slot, lang, key, url, duration,
text, label}]. In a video a clip becomes a normal Scene whose visual and
audio are the clip itself (motion = "host"): the voice and slide jobs skip
it (it already has audio and a visual) and the renderer plays it with its
own sound, fitted to 16:9 over a blurred copy of itself.
"""
from __future__ import annotations

import json
import random
import subprocess
from pathlib import Path

SLOTS = ("intro", "engage", "outro")
LANGS = ("te", "en")
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}
MAX_CLIP_SECONDS = 90.0
HOST_MOTION = "host"  # Scene.motion marker for a host clip scene
SLOT_LABELS = {"intro": "Intro", "engage": "Engagement", "outro": "Subscribe outro"}


def clip_lang(language: str | None) -> str:
    """Video language code (te-IN / en-IN / en-US) -> clip language tag."""
    return "en" if (language or "").startswith("en") else "te"


def load_clips(raw) -> list[dict]:
    """channels.host_clips (JSON text or list) -> clean list of clip dicts."""
    try:
        data = json.loads(raw) if isinstance(raw, str) else (raw or [])
    except Exception:
        return []
    out = []
    for c in data if isinstance(data, list) else []:
        if not isinstance(c, dict) or c.get("slot") not in SLOTS or c.get("lang") not in LANGS:
            continue
        if not isinstance(c.get("url"), str) or not c["url"]:
            continue
        try:
            dur = float(c.get("duration") or 0)
        except (TypeError, ValueError):
            dur = 0.0
        out.append({
            "id": str(c.get("id") or ""),
            "slot": c["slot"],
            "lang": c["lang"],
            "key": str(c.get("key") or ""),
            "url": c["url"],
            "duration": round(dur, 3),
            "text": str(c.get("text") or "").strip()[:600],
            "label": str(c.get("label") or "").strip()[:80],
        })
    return out


def dump_clips(clips: list[dict]) -> str:
    return json.dumps(clips, ensure_ascii=False)


def pick_clips(clips: list[dict], lang: str, seed: int = 0) -> dict:
    """Clips for one video: one intro, the engagement clips (shuffled so
    back-to-back videos don't repeat the same order), one outro."""
    rnd = random.Random(seed)
    mine = [c for c in clips if c["lang"] == lang]

    def one(slot):
        pool = [c for c in mine if c["slot"] == slot]
        return rnd.choice(pool) if pool else None

    engage = [c for c in mine if c["slot"] == "engage"]
    rnd.shuffle(engage)
    return {"intro": one("intro"), "engage": engage, "outro": one("outro")}


def engage_after(n_facts: int) -> list[int]:
    """Fact numbers (1-based, in video order) after which an engagement clip
    plays: after the 2nd fact, then every 3rd — never after the last fact
    (the recap and outro follow it). 7 facts -> [2, 5]; 10 -> [2, 5, 8]."""
    return [k for k in range(2, n_facts, 3)]


def plan_host_scenes(units: list[dict], fact_slides: list[int], picked: dict) -> list[dict]:
    """Insert host clips into the spoken units of a facts video.

    units: expand_scenes() output ({narration, slide, reveal, show}).
    fact_slides: slide indexes of the fact slides, in video order.
    Returns the units with host entries ({"host": clip, "slot": slot}) added:
    intro first, engagement clips after the planned facts (cycling through
    the clips if there are fewer clips than breaks — at most one repeat
    each), outro last."""
    out: list[dict] = []
    if picked.get("intro"):
        out.append({"host": picked["intro"], "slot": "intro"})
    engage = list(picked.get("engage") or [])
    breaks = engage_after(len(fact_slides))
    if engage:
        breaks = breaks[: len(engage) * 2]
    else:
        breaks = []
    after_slide = {fact_slides[k - 1]: i for i, k in enumerate(breaks)}
    for j, u in enumerate(units):
        out.append(u)
        last_of_slide = j + 1 == len(units) or units[j + 1].get("slide") != u.get("slide")
        if last_of_slide and u.get("slide") in after_slide:
            out.append({"host": engage[after_slide[u["slide"]] % len(engage)], "slot": "engage"})
    if picked.get("outro"):
        out.append({"host": picked["outro"], "slot": "outro"})
    return out


def probe_clip(path: Path) -> dict:
    """ffprobe a clip: {duration, width, height, has_audio}. Raises ValueError
    when the file isn't a usable video."""
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height",
             "-of", "json", str(path)],
            capture_output=True, text=True, timeout=60,
        )
        info = json.loads(r.stdout or "{}")
    except Exception as e:
        raise ValueError(f"Could not read the video ({str(e)[:120]})")
    streams = info.get("streams") or []
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    if not video:
        raise ValueError("This file has no video track")
    try:
        dur = float((info.get("format") or {}).get("duration") or 0)
    except (TypeError, ValueError):
        dur = 0.0
    if dur <= 0.5:
        raise ValueError("The clip is too short")
    return {
        "duration": dur,
        "width": int(video.get("width") or 0),
        "height": int(video.get("height") or 0),
        "has_audio": any(s.get("codec_type") == "audio" for s in streams),
    }
