"""World-class visual prompt builder: topic-anchored, channel-consistent.

Every AI-generated visual (scene still, GIF source, video clip, thumbnail
base) goes through build_visual_prompt so all images in a video share:
1. The same topic anchor (the video's title) — every prompt is tied to the
   video's subject, not a generic interpretation of one scene line.
2. The same channel visual-style lock — the channel's visual_style_prompt,
   else the style-reference image description, else the documentary default.
3. A fixed quality suffix (photorealistic, cinematic 16:9, no text/watermark).
"""
from __future__ import annotations

DEFAULT_VISUAL_STYLE = (
    "photorealistic cinematic documentary still, historically accurate period "
    "detail, muted natural colour palette, soft directional light, subtle film "
    "grain, shallow depth of field, ultra-detailed, 16:9 cinematic composition, "
    "no text, no watermark, no logo"
)


def _clean(text: str) -> str:
    return " ".join((text or "").split()).strip()


def _cap(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].strip()


def build_visual_prompt(
    base_prompt: str,
    *,
    topic_anchor: str = "",
    channel_style: str = "",
    style_image_desc: str = "",
) -> str:
    base = _clean(base_prompt)
    anchor = _cap(_clean(topic_anchor), 140)
    style = _cap(_clean(channel_style) or _clean(style_image_desc), 600)
    parts: list[str] = []
    if anchor:
        parts.append(f"Scene from a documentary about {anchor}")
    if base:
        parts.append(base)
    if style:
        parts.append(style)
    parts.append(DEFAULT_VISUAL_STYLE)
    return ". ".join(p.rstrip(".") for p in parts if p) + "."
