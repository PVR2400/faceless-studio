"""Claude client for script generation (Phase 1 milestone 3).

Uses structured output via a forced tool call: the model must return its
answer as the `create_video_script` tool input, which we validate with
Pydantic before it touches the database.
"""
from __future__ import annotations

import anthropic
from pydantic import BaseModel

from ..config import settings


class SceneSpec(BaseModel):
    narration: str
    visual_prompt: str
    motion: str | None = None


class ScriptResult(BaseModel):
    title: str
    description: str
    tags: list[str]
    script: str
    scenes: list[SceneSpec]


LANGUAGE_NAMES = {
    "te-IN": "Telugu",
    "en-IN": "English (India)",
    "en-US": "English (United States)",
}

MOTIONS = ["zoom_in", "zoom_out", "pan_left", "pan_right"]

SCRIPT_TOOL = {
    "name": "create_video_script",
    "description": (
        "Return the complete video package: title, description, tags, the full "
        "narration script, and the scene-by-scene breakdown."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "title": {"type": "string", "description": "YouTube title, under 60 characters"},
            "description": {"type": "string", "description": "2-3 sentences plus a subscribe line"},
            "tags": {
                "type": "array",
                "items": {"type": "string"},
                "description": "8-12 relevant tags",
            },
            "script": {
                "type": "string",
                "description": "The full narration text. Must equal the concatenation of all scene narrations.",
            },
            "scenes": {
                "type": "array",
                "description": "One entry per scene, in order.",
                "items": {
                    "type": "object",
                    "properties": {
                        "narration": {
                            "type": "string",
                            "description": "Spoken narration for this scene, in the channel language.",
                        },
                        "visual_prompt": {
                            "type": "string",
                            "description": "One concrete image/clip prompt in English. Photorealistic, cinematic, no text, no watermark.",
                        },
                        "motion": {
                            "type": "string",
                            "enum": MOTIONS,
                            "description": "Camera motion for this scene; vary consecutive scenes.",
                        },
                    },
                    "required": ["narration", "visual_prompt"],
                },
            },
        },
        "required": ["title", "description", "tags", "script", "scenes"],
    },
}

SYSTEM_TEMPLATE = """You write scripts for faceless documentary/explainer YouTube videos. A voice actor reads your narration over generated visuals, scene by scene.

Hard rules:
- Write ALL narration in {language}. Write visual prompts ONLY in English.
- Hook: the first 15 seconds must open with a strong hook — a surprising fact, question, or bold claim. No greetings, no channel intro.
- Give one original angle or analysis. Do not merely recap well-known facts.
- Length: aim for approximately {target_words} words of narration in total.
- Scenes: one scene = roughly 8-15 seconds of narration (about 20-35 words). The scene narrations concatenated must equal the full script exactly.
- Visual prompts: one concrete image or short clip per scene. Photorealistic, cinematic, specific subject and setting, no text overlays, no watermarks. Vary subjects across scenes.
- Motion: pick per scene from zoom_in, zoom_out, pan_left, pan_right. Vary consecutive scenes; slow zoom_in works well for emphasis.
- Title: curiosity-driven, under 60 characters, no false clickbait. Description: 2-3 sentences plus a short subscribe invitation.
- Never give medical or financial advice. No disallowed content.
- Return everything through the create_video_script tool."""


def _extract_result(response) -> ScriptResult:
    for block in response.content:
        if getattr(block, "type", None) == "tool_use" and block.name == "create_video_script":
            result = ScriptResult.model_validate(block.input)
            for scene in result.scenes:
                if scene.motion not in MOTIONS:
                    scene.motion = None
            return result
    raise ValueError("Claude response did not include a create_video_script tool call")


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
    response = await client.messages.create(
        model=settings.CLAUDE_MODEL,
        max_tokens=16384,
        system=SYSTEM_TEMPLATE.format(language=language_name, target_words=target_words),
        messages=[
            {
                "role": "user",
                "content": (
                    f"Topic: {topic}\n\n"
                    f"Channel style guidance:\n{style_prompt or '(none)'}\n\n"
                    "Write the complete package now via the create_video_script tool."
                ),
            }
        ],
        tools=[SCRIPT_TOOL],
        tool_choice={"type": "tool", "name": "create_video_script"},
    )
    result = _extract_result(response)
    if not result.scenes:
        raise ValueError("Claude returned no scenes")
    return result
