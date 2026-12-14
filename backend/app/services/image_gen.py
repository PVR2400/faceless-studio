"""Shared AI image generation dispatch (scene visuals + thumbnails).

IMAGE_PROVIDER selects the provider:
- fal | gemini | pollinations | openai: that provider only.
- auto: try configured providers in quality order — fal (if key set) ->
  OpenAI (if key set) -> Gemini (if key set) -> Pollinations (free) —
  falling through on any failure (e.g. exhausted/locked balance), so a
  dead provider never blocks generation while a free fallback exists.
"""
from __future__ import annotations

from ..config import settings
from .fal_ai import generate_image as fal_generate_image
from .gemini import generate_image as gemini_generate_image
from .openai_images import generate_image as openai_generate_image
from .pollinations import generate_image as pollinations_generate_image


async def generate_image_any(prompt: str) -> tuple[bytes, str]:
    provider = (settings.IMAGE_PROVIDER or "fal").strip().lower()
    if provider == "gemini":
        return await gemini_generate_image(prompt)
    if provider == "pollinations":
        return await pollinations_generate_image(prompt)
    if provider == "openai":
        return await openai_generate_image(prompt)
    if provider == "auto":
        errors: list[str] = []
        if settings.FAL_API_KEY:
            try:
                return await fal_generate_image(prompt)
            except Exception as e:  # locked/exhausted/missing model etc.
                errors.append(f"fal: {str(e)[:160]}")
        if settings.OPENAI_API_KEY:
            try:
                return await openai_generate_image(prompt)
            except Exception as e:
                errors.append(f"openai: {str(e)[:160]}")
        if settings.GEMINI_API_KEY:
            try:
                return await gemini_generate_image(prompt)
            except Exception as e:
                errors.append(f"gemini: {str(e)[:160]}")
        try:
            return await pollinations_generate_image(prompt)
        except Exception as e:
            errors.append(f"pollinations: {str(e)[:160]}")
        raise RuntimeError("All image providers failed — " + "; ".join(errors))
    return await fal_generate_image(prompt)


def provider_label() -> str:
    provider = (settings.IMAGE_PROVIDER or "fal").strip().lower()
    if provider == "auto":
        return "auto(fal>openai>gemini>pollinations)"
    if provider == "openai":
        return f"openai/{settings.OPENAI_IMAGE_MODEL}({settings.OPENAI_IMAGE_QUALITY})"
    if provider == "gemini":
        return f"gemini/{settings.GEMINI_IMAGE_MODEL}"
    if provider == "pollinations":
        return "pollinations/flux"
    return f"fal/{settings.FAL_IMAGE_MODEL}"
