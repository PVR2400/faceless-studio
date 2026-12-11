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
- Scenes: one scene = roughly 8-15 seconds of narration (about 20-35 words). Write the narration ONLY inside the scenes — do not repeat the full script anywhere else.
- Visual prompts: one concrete image or short clip per scene. Photorealistic, cinematic, specific subject and setting, no text overlays, no watermarks. Vary subjects across scenes.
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


async def generate_script(
    topic: str,
    style_prompt: str,
    language: str = "te-IN",
    target_words: int = 1500,
) -> ScriptResult:
    """Call Claude to generate a full video package for `topic`."""
    if not settings.ANTHROPIC_API_KEY:
        raise RuntimeError("ANTHROPIC_API_KEY is not set")

    language_name = LANGUAGE_NAMES.get(language, language)
    client_kwargs: dict = {"api_key": settings.ANTHROPIC_API_KEY}
    base_url = settings.ANTHROPIC_BASE_URL.strip()
    if base_url:
        # e.g. OpenRouter's Anthropic-compatible endpoint
        client_kwargs["base_url"] = base_url
    client = anthropic.AsyncAnthropic(**client_kwargs)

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
                    f"Channel style guidance:\n{style_prompt or '(none)'}\n\n"
                    "Write the complete package now."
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
