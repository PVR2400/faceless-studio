"""World-class visual prompt builder: topic-anchored, channel-consistent.

Every AI-generated visual (scene still, GIF source, video clip, thumbnail
base) goes through build_visual_prompt so all images in a video share:
1. The same topic anchor (the video's title) — every prompt is tied to the
   video's subject, not a generic interpretation of one scene line.
2. The same channel visual-style lock — the channel's visual_style_prompt
   (grade/mood words only), else the documentary default grade.
   NOTE: style_image_desc is intentionally NOT appended here. It describes the
   specific people/objects/composition of a reference image, and appending it
   makes the image model paint those subjects into every unrelated scene
   (observed: a cloned finance channel's stern-banker/chess description leaked
   into a temple video). It still guides Claude SCRIPT prompts separately.
3. A fixed quality suffix (photorealistic, cinematic 16:9, no text/watermark,
   no unrelated subjects).
"""
from __future__ import annotations

DEFAULT_VISUAL_STYLE = (
    "photorealistic cinematic documentary still, historically accurate period "
    "detail, muted natural colour palette, soft directional light, subtle film "
    "grain, shallow depth of field, ultra-detailed, 16:9 cinematic composition, "
    "show only the subjects described in this scene, no unrelated people, "
    "objects, charts or graphics, no text, no watermark, no logo"
)


def _clean(text: str) -> str:
    return " ".join((text or "").split()).strip()


def _cap(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].strip()


import json
import math

# Rotating shot types for sub-visuals within one scene: same subject/style,
# different camera — the montage feel of a real documentary edit.
SHOT_MODIFIERS = [
    "wide establishing shot",
    "medium shot",
    "close-up detail shot",
    "alternate cinematic angle",
    "dramatic view",
    "intimate detail shot",
    "overhead-style view",
    "ground-level immersive view",
]

WORDS_PER_SECOND = 2.17  # ~130 wpm documentary narration pace


def estimate_duration_seconds(narration: str, audio_duration: float | None) -> float:
    if audio_duration and audio_duration > 0:
        return float(audio_duration)
    words = len((narration or "").split())
    return words / WORDS_PER_SECOND if words else 0.0


def narration_chunks(narration: str, n: int) -> list[str]:
    """Split narration into n word-balanced chunks, one per sub-visual beat."""
    words = (narration or "").split()
    if n <= 1 or not words:
        return [narration.strip()] if narration else []
    size = math.ceil(len(words) / n)
    return [" ".join(words[i : i + size]) for i in range(0, len(words), size)][:n]


def plan_sub_visuals(
    base_prompt: str,
    narration: str,
    duration_seconds: float,
    segment_seconds: float = 5.0,
    max_shots: int = 8,
) -> list[dict]:
    """Plan the visual beats for one scene: a new image roughly every
    segment_seconds. Each beat prompt = shot modifier + base prompt +
    the narration slice spoken over it (keeps images tied to the words)."""
    seg = segment_seconds if segment_seconds and segment_seconds >= 2 else 5.0
    n = int(math.ceil(duration_seconds / seg)) if duration_seconds > 0 else 1
    n = max(1, min(n, max_shots))
    chunks = narration_chunks(narration, n)
    while len(chunks) < n:
        chunks.append("")
    plans: list[dict] = []
    for i in range(n):
        modifier = SHOT_MODIFIERS[i % len(SHOT_MODIFIERS)] if n > 1 else ""
        prompt = " ".join(p for p in [modifier + (", " if modifier else ""), base_prompt.strip()] if p).strip()
        if chunks[i]:
            prompt = f"{prompt} — moment being narrated: \"{chunks[i][:180]}\""
        plans.append(
            {
                "prompt": prompt,
                "narration": chunks[i],
                "words": len(chunks[i].split()),
                "shot": modifier,
            }
        )
    return plans


def saved_beats(raw: str | None) -> list[dict] | None:
    """Parse user-saved visual beats (scenes.visual_beats JSON). Returns the
    enabled, non-empty beats as generation plans, or None to auto-plan."""
    if not raw:
        return None
    try:
        parsed = json.loads(raw)
    except Exception:
        return None
    if not isinstance(parsed, list):
        return None
    out: list[dict] = []
    for b in parsed:
        if not isinstance(b, dict) or b.get("enabled", True) is False:
            continue
        prompt = str(b.get("prompt") or "").strip()
        if not prompt:
            continue
        narration = str(b.get("narration") or "")
        try:
            words = int(b.get("words") or len(narration.split()))
        except (TypeError, ValueError):
            words = len(narration.split())
        out.append(
            {
                "prompt": prompt,
                "narration": narration,
                "words": words,
                "shot": str(b.get("shot") or ""),
            }
        )
    return out or None


def build_visual_prompt(
    base_prompt: str,
    *,
    topic_anchor: str = "",
    channel_style: str = "",
    style_image_desc: str = "",
) -> str:
    base = _clean(base_prompt)
    anchor = _cap(_clean(topic_anchor), 140)
    # style_image_desc deliberately unused here (see module docstring): only an
    # explicit grade-style lock may be appended, never a subject description.
    style = _cap(_clean(channel_style), 600)
    parts: list[str] = []
    if anchor:
        parts.append(f"Scene from a documentary about {anchor}")
    if base:
        parts.append(base)
    if style:
        parts.append(style)
    parts.append(DEFAULT_VISUAL_STYLE)
    return ". ".join(p.rstrip(".") for p in parts if p) + "."
