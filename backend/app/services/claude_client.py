"""Claude client for script generation (Phase 1 milestone 3)."""
from __future__ import annotations

import asyncio
from typing import TypedDict


class ScriptResult(TypedDict):
    title: str
    description: str
    tags: list[str]
    script: str
    scenes: list[dict]


async def generate_script(
    topic: str,
    style_prompt: str,
    language: str = "te-IN",
    target_words: int = 1500,
) -> ScriptResult:
    """Call Claude to generate a script + scenes.

    TODO (milestone 3): implement with Anthropic SDK structured output.
    """
    raise NotImplementedError("Script generation not yet implemented (milestone 3)")