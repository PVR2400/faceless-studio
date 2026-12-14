"""Manual script import: turn pasted text into scenes locally (no Claude API).

Two accepted formats, auto-detected:
1. Scene format (e.g. produced by asking the Claude app/chat to reply in this
   shape)::

       Scene 1
       Narration: ...
       Visual prompt: ...

   Narration/visual-prompt pairs are preserved as-is.
2. Plain script (full narration text). Split into scenes by grouping
   sentences up to ``words_per_scene`` words, flushing at paragraph breaks.
   Keywords are derived from the narration for stock search.

This module is pure text processing — no network, no API credits.
"""
from __future__ import annotations

import re

from .stock import derive_query

_MARKER = re.compile(
    r"(?im)^[ \t]*"
    r"(scene\s*\d+\s*[:.\-]?|narration\s*:|visual prompt\s*:|image prompt\s*:|voice\s*:)"
    r"[ \t]*"
)
_INLINE_LABEL = re.compile(
    r"\s+(?=(?:narration|visual prompt|image prompt|voice)\s*:)", re.IGNORECASE
)
_SENTENCE = re.compile(r"[^.!?।\n]+(?:[.!?।]+[\"'’)\]]*|\Z)")


def _wc(text: str) -> int:
    return len(text.split())


def _finish(scenes: list[dict], cur: dict) -> None:
    narration = " ".join(cur.get("narration", "").split()).strip()
    if not narration:
        return
    visual = " ".join(cur.get("visual", "").split()).strip()
    keywords = derive_query(visual or narration)
    scenes.append(
        {
            "narration": narration,
            # Plain scripts get the keyword phrase as a basic visual prompt so
            # Fetch photo / Generate AI have something to work with.
            "visual_prompt": visual or keywords,
            "image_keywords": keywords,
        }
    )


def _parse_scene_format(text: str) -> list[dict]:
    # Allow "Scene 1 — Narration: ... Visual prompt: ..." on one line.
    text = _INLINE_LABEL.sub("\n", text)
    parts = _MARKER.split(text)
    # parts: [preamble, marker, content, marker, content, ...]
    scenes: list[dict] = []
    cur: dict = {"narration": "", "visual": ""}
    mode = None  # "narration" | "visual" | None (preamble)
    after_heading = False
    # re.split with one capture group alternates: [pre, marker, content, ...]
    for idx, part in enumerate(parts):
        if idx % 2 == 1:  # a marker token
            low = part.strip().lower()
            if low.startswith("scene"):
                _finish(scenes, cur)
                cur = {"narration": "", "visual": ""}
                mode = "narration"  # text right after a heading is narration
                after_heading = True
            elif low in ("narration:", "voice:"):
                if cur.get("visual"):
                    _finish(scenes, cur)
                    cur = {"narration": "", "visual": ""}
                mode = "narration"
                after_heading = False
            else:  # visual prompt: / image prompt:
                mode = "visual"
                after_heading = False
            continue
        # content chunk (idx 0 is the preamble before the first marker)
        if idx == 0 or mode is None:
            continue
        chunk = part.strip()
        if not chunk:
            continue
        if (
            after_heading
            and _wc(chunk) <= 8
            and not re.search(r"[.!?।]\s*$", chunk)
        ):
            continue  # scene-heading title like "Scene 1: The Hook" — not narration
        after_heading = False
        key = "visual" if mode == "visual" else "narration"
        cur[key] = (cur[key] + " " + chunk).strip()
    _finish(scenes, cur)
    return scenes


def _sentences_of(paragraph: str) -> list[str]:
    out: list[str] = []
    for line in paragraph.splitlines():
        line = line.strip().lstrip("#").strip()
        line = re.sub(r"^[-*•]\s*", "", line)
        if not line:
            continue
        for m in _SENTENCE.finditer(line):
            s = m.group(0).strip()
            if s:
                out.append(s)
    return out


def _parse_plain(text: str, words_per_scene: int) -> list[dict]:
    target = max(15, min(80, int(words_per_scene or 40)))
    scenes: list[dict] = []
    for para in re.split(r"\n\s*\n", text):
        if not para.strip():
            continue
        cur: list[str] = []
        cur_words = 0

        def flush() -> None:
            nonlocal cur, cur_words
            if cur:
                _finish(scenes, {"narration": " ".join(cur), "visual": ""})
            cur, cur_words = [], 0

        for sent in _sentences_of(para):
            w = _wc(sent)
            if w > target * 2:
                # One very long sentence: hard-split on word boundaries.
                flush()
                words = sent.split()
                for i in range(0, len(words), target):
                    _finish(
                        scenes,
                        {"narration": " ".join(words[i : i + target]), "visual": ""},
                    )
                continue
            if cur and cur_words >= target:
                flush()
            cur.append(sent)
            cur_words += w
        flush()
    return scenes


def insert_channel_cta(
    scenes: list[dict],
    intro_text: str | None,
    mid_text: str | None,
    end_text: str | None,
) -> list[dict]:
    """Insert the channel's standard intro/subscribe scenes verbatim
    (start / middle / end) — mirrors workers/script_job.py for Automated."""
    out = list(scenes)
    intro = (intro_text or "").strip()
    mid = (mid_text or "").strip()
    end = (end_text or "").strip()
    if intro:
        out.insert(
            0,
            {
                "narration": intro,
                "visual_prompt": (
                    "Cinematic opening establishing shot, dramatic warm "
                    "documentary light, channel intro moment, no text"
                ),
                "image_keywords": "cinematic opening documentary",
                "motion": "zoom_in",
                "words": len(intro.split()),
            },
        )
    if mid:
        at = max(1, len(out) // 2)
        out.insert(
            at,
            {
                "narration": mid,
                "visual_prompt": (
                    "Warm cinematic pause moment in a documentary, soft "
                    "engaging light, viewer reminder beat, no text"
                ),
                "image_keywords": "documentary pause warm light",
                "motion": "zoom_out",
                "words": len(mid.split()),
            },
        )
    if end:
        out.append(
            {
                "narration": end,
                "visual_prompt": (
                    "Cinematic closing sunset over a city skyline, "
                    "reflective documentary ending, no text"
                ),
                "image_keywords": "sunset skyline closing",
                "motion": "zoom_out",
                "words": len(end.split()),
            }
        )
    return out


def parse_script_import(text: str, words_per_scene: int = 40) -> list[dict]:
    """Return [{narration, visual_prompt, image_keywords}, ...] (maybe empty)."""
    text = (text or "").strip()
    if not text:
        return []
    if re.search(r"(?im)^[ \t]*(scene\s*\d+|narration\s*:|visual prompt\s*:)", text):
        scenes = _parse_scene_format(text)
        if scenes:
            return scenes
    return _parse_plain(text, words_per_scene)
