"""Sarvam TTS client (Phase 1 milestone 4)."""
from __future__ import annotations


async def synthesize(
    text: str,
    api_key: str = "",
    language: str = "te-IN",
    voice_id: str | None = None,
) -> bytes:
    """Synthesize speech from text using Sarvam Bulbul v3.

    TODO (milestone 4): implement per https://docs.sarvam.ai
    """
    raise NotImplementedError("Sarvam TTS not yet implemented (milestone 4)")