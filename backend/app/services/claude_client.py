"""Claude client for script generation (Phase 1 milestone 3).

Uses Structured Outputs (`messages.parse` with a Pydantic output_format):
the newest Claude models reject forced `tool_choice`, so the response schema
is enforced by the API and returned as a validated `ScriptResult`.
"""
from __future__ import annotations

import anthropic
from pydantic import BaseModel

from ..config import settings


class SceneSpec(BaseModel):
    narration: str
    visual_prompt: str
    image_keywords: str | None = None
    motion: str | None = None


class ScriptResult(BaseModel):
    title: str
    description: str
    tags: list[str]
    # NOTE: no full-script field — the worker reassembles video.script from
    # scene narrations. Duplicating it burned ~40% of the output-token budget
    # and caused truncation on Telugu (heavy tokenization).
    scenes: list[SceneSpec]


LANGUAGE_NAMES = {
    "te-IN": "Telugu",
    "en-IN": "English (India)",
    "en-US": "English (United States)",
}

MOTIONS = ["zoom_in", "zoom_out", "pan_left", "pan_right"]

SYSTEM_TEMPLATE = """You write scripts for faceless documentary/explainer YouTube videos. A voice actor reads your narration over generated visuals, scene by scene.

Hard rules:
- Write ALL narration in {language}. Write visual prompts ONLY in English.
- Hook: the first 15 seconds must open with a strong hook — a surprising fact, question, or bold claim. No greetings, no channel intro.
- Give one original angle or analysis. Do not merely recap well-known facts.
- Length: aim for approximately {target_words} words of narration in total.
- Numbers in narration: write them as WORDS in the narration language, never digits — especially years. Telugu year style: 1983 = పంతొమ్మిది వందల ఎనభై మూడు (never digits, never ఒక వేయి తొమ్మిది వందల ఎనభై మూడు). Percentages and counts likewise in words.
- Scenes: one scene = roughly 7-12 seconds of narration (about 15-25 words), one clear visual beat per scene. Write the narration ONLY inside the scenes — do not repeat the full script anywhere else.
- Visual prompts (CONSISTENCY LOCK — all scenes must look like frames from ONE film):
  * First invent ONE shared style recipe for the whole video (era + palette + lighting + medium, e.g. "sepia-toned photorealistic historical reenactment, soft morning light, muted earthy palette, 35mm film grain") and repeat those EXACT style words at the end of EVERY visual prompt.
  * Repeat the video's key subjects, places and names VERBATIM in every prompt where they appear (identical wording each time, never synonyms) so people/places stay consistent.
  * Each prompt captures ONE concrete moment: specific subject + action + setting + era + lighting detail. Photorealistic, cinematic, historically accurate, no text overlays, no watermarks. Vary the moment across scenes, never the style.
- image_keywords: a 3-6 word English stock-photo search phrase for this scene (concrete nouns + setting, e.g. 'rocket launch pad sunrise').
- Motion: pick per scene from zoom_in, zoom_out, pan_left, pan_right. Vary consecutive scenes; slow zoom_in works well for emphasis.
- Title: curiosity-driven, under 60 characters, no false clickbait. Description: 2-3 sentences plus a short subscribe invitation.
- Never give medical or financial advice. No disallowed content."""


def _extract_parsed(response) -> ScriptResult:
    """Pull the structured result out of a (streamed) ParsedMessage.

    SDK versions differ: non-streaming parse() sets `.parsed`; streamed
    messages expose `.parsed_output` on the message / text blocks. Fall back
    to parsing the raw JSON text as a last resort.
    """
    import json

    for obj in (response, *getattr(response, "content", [])):
        val = getattr(obj, "parsed_output", None)
        if val is None:
            val = getattr(obj, "parsed", None)
        if val is not None:
            return val if isinstance(val, ScriptResult) else ScriptResult.model_validate(val)

    text = "".join(getattr(b, "text", "") or "" for b in getattr(response, "content", []))
    if text.strip():
        return ScriptResult.model_validate(json.loads(text))
    raise ValueError("Claude response contained no structured output")


def _make_client() -> anthropic.AsyncAnthropic:
    if not settings.ANTHROPIC_API_KEY:
        raise RuntimeError("ANTHROPIC_API_KEY is not set")
    client_kwargs: dict = {"api_key": settings.ANTHROPIC_API_KEY}
    base_url = settings.ANTHROPIC_BASE_URL.strip()
    if base_url:
        # e.g. OpenRouter's Anthropic-compatible endpoint
        client_kwargs["base_url"] = base_url
    return anthropic.AsyncAnthropic(**client_kwargs)


async def analyze_style_image(image_bytes: bytes, mime_type: str = "image/png") -> str:
    """Describe a reference image's visual style for later prompt generation."""
    import base64

    client = _make_client()
    response = await client.messages.create(
        model=settings.CLAUDE_MODEL,
        max_tokens=800,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": mime_type,
                            "data": base64.b64encode(image_bytes).decode(),
                        },
                    },
                    {
                        "type": "text",
                        "text": (
                            "Describe this image's VISUAL STYLE so it can be recreated "
                            "in image-generation prompts: subject treatment, composition, "
                            "color palette, lighting, mood, texture/render style, and "
                            "camera feel. One concise paragraph, no fluff."
                        ),
                    },
                ],
            }
        ],
    )
    parts = [
        getattr(b, "text", "") for b in response.content if getattr(b, "type", "") == "text"
    ]
    desc = " ".join(p.strip() for p in parts if p and p.strip()).replace("**", "").strip()
    if not desc:
        raise RuntimeError("Style analysis returned no description")
    return desc


class SeoResult(BaseModel):
    titles: list[str]
    description: str
    tags: list[str]


SEO_SYSTEM = """You are a YouTube SEO strategist for faceless documentary/explainer videos.

Titles (give exactly 5):
- Mix: 3 in the video's language (native script), 2 in English.
- Curiosity-gap + concrete stakes: numbers, extremes, named entities, open loops ("what happened next").
- Under 60 characters each. Power words allowed; never false/misleading clickbait.
- No ALL-CAPS shouting, no emoji spam (at most one emoji in one title).

Description (video language, ~150-220 words):
- First 2 lines: hook + primary keywords (these appear in search results).
- Body: expand the topic with searchable keywords naturally; mention key names/numbers from the script.
- End with: a subscribe invitation line, then 10-15 hashtags on their own last line(s).
- Plain text with line breaks; no markdown tables.

Tags: 10-15 short searchable phrases (mixed video language + English), lowercase, no '#'."""


async def generate_seo_metadata(
    topic: str,
    script: str,
    language: str = "te-IN",
    channel_name: str = "",
) -> SeoResult:
    """Generate viral title options + SEO description/tags for a video."""
    client = _make_client()
    language_name = LANGUAGE_NAMES.get(language, language)
    response = await client.messages.parse(
        model=settings.CLAUDE_MODEL,
        max_tokens=4000,
        system=SEO_SYSTEM,
        messages=[
            {
                "role": "user",
                "content": (
                    f"Channel: {channel_name or '(unknown)'}\n"
                    f"Topic: {topic}\n"
                    f"Video language: {language_name}\n\n"
                    f"Script excerpt:\n{(script or '')[:6000]}\n\n"
                    "Return 5 title options, the SEO description (hashtags at the end), and tags."
                ),
            }
        ],
        output_format=SeoResult,
    )
    result = getattr(response, "parsed", None)
    if result is None:
        result = getattr(response, "parsed_output", None)
    if result is None:
        for block in getattr(response, "content", []):
            val = getattr(block, "parsed_output", None) or getattr(block, "parsed", None)
            if val is not None:
                result = val
                break
    if result is None:
        raise ValueError(f"Claude returned no SEO metadata (stop_reason={response.stop_reason})")
    if not isinstance(result, SeoResult):
        result = SeoResult.model_validate(result)
    result.titles = [t.strip() for t in result.titles if t and t.strip()][:5]
    if not result.titles:
        raise ValueError("Claude returned no titles")
    return result


async def generate_script(
    topic: str,
    style_prompt: str,
    language: str = "te-IN",
    target_words: int = 1500,
    style_transcript: str = "",
    style_image_desc: str = "",
) -> ScriptResult:
    """Call Claude to generate a full video package for `topic`."""
    language_name = LANGUAGE_NAMES.get(language, language)
    client = _make_client()

    # Streaming is required for large max_tokens (non-streaming requests are
    # capped at ~10 minutes by the SDK); structured output works the same.
    async with client.messages.stream(
        model=settings.CLAUDE_MODEL,
        max_tokens=64000,
        system=SYSTEM_TEMPLATE.format(language=language_name, target_words=target_words),
        messages=[
            {
                "role": "user",
                "content": (
                    f"Topic: {topic}\n\n"
                    f"Channel style guidance:\n{style_prompt or '(none)'}\n"
                    + (
                        "\nReference IMAGE style — copy ONLY its colour palette, lighting, mood and medium into your visual prompts. Do NOT copy its people, objects, props or composition (they belong to that reference's topic, not this video):\n"
                        f"{style_image_desc[:2000]}\n"
                        if style_image_desc.strip()
                        else ""
                    )
                    + (
                        "\nReference TRANSCRIPT — match its structure, pacing, hook style "
                        "and tone; do NOT copy its content or facts:\n"
                        f"{style_transcript[:6000]}\n"
                        if style_transcript.strip()
                        else ""
                    )
                    + "\nWrite the complete package now."
                ),
            }
        ],
        output_format=ScriptResult,
    ) as stream:
        response = await stream.get_final_message()

    if response.stop_reason == "max_tokens":
        raise ValueError(
            "Claude output was truncated (max_tokens). Try fewer target words."
        )
    try:
        result = _extract_parsed(response)
    except Exception as e:
        raise ValueError(
            f"Could not extract structured output (stop_reason={response.stop_reason}): {e}"
        ) from e
    for scene in result.scenes:
        if scene.motion not in MOTIONS:
            scene.motion = None
    if not result.scenes:
        raise ValueError("Claude returned no scenes")
    return result


class CtaTexts(BaseModel):
    intro_text: str
    subscribe_mid_text: str
    subscribe_end_text: str


CTA_SYSTEM = """You write short spoken channel intro/subscribe lines for a faceless YouTube documentary channel. A voice actor reads them VERBATIM in every video, so they must work for any topic on the channel.

Rules:
- Write all three lines in {language} only (native script). Short, natural spoken style, 1-2 sentences each.
- intro_text: warm welcome greeting that NAMES the channel and sets a documentary storytelling tone. No topic-specific claims (it is reused on every video).
- subscribe_mid_text: a gentle mid-video reminder to subscribe for more stories like this one. Natural pause point, never begging or pushy.
- subscribe_end_text: friendly closing — thank the viewer, invite them to the next video, and remind them to subscribe.
- No hashtags, no markdown, no stage directions — just the spoken lines."""


async def generate_cta_texts(channel_name: str, language: str = "te-IN", style_prompt: str = "") -> CtaTexts:
    """Generate channel-standard intro/subscribe lines with Claude (for review before saving)."""
    client = _make_client()
    language_name = LANGUAGE_NAMES.get(language, language)
    response = await client.messages.parse(
        model=settings.CLAUDE_MODEL,
        max_tokens=1000,
        system=CTA_SYSTEM.format(language=language_name),
        messages=[
            {
                "role": "user",
                "content": (
                    f"Channel name: {channel_name or '(unknown)'}\n"
                    f"Channel style guidance:\n{style_prompt or '(none)'}\n\n"
                    "Write the intro, mid-video subscribe reminder, and closing subscribe note."
                ),
            }
        ],
        output_format=CtaTexts,
    )
    result = getattr(response, "parsed", None) or getattr(response, "parsed_output", None)
    if result is None:
        for block in getattr(response, "content", []):
            val = getattr(block, "parsed_output", None) or getattr(block, "parsed", None)
            if val is not None:
                result = val
                break
    if result is None:
        raise ValueError(f"Claude returned no CTA texts (stop_reason={response.stop_reason})")
    if not isinstance(result, CtaTexts):
        result = CtaTexts.model_validate(result)
    result.intro_text = result.intro_text.strip()
    result.subscribe_mid_text = result.subscribe_mid_text.strip()
    result.subscribe_end_text = result.subscribe_end_text.strip()
    if not result.intro_text:
        raise ValueError("Claude returned an empty intro line")
    return result
