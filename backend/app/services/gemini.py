"""Google Gemini image generation client (Phase 1 milestone 5.5).

REST: POST https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key=<API_KEY>
Body: {"contents": [{"parts": [{"text": prompt}]}],
       "generationConfig": {"responseModalities": ["IMAGE"],
                            "imageConfig": {"aspectRatio": "16:9"}}}
Resp: candidates[].content.parts[].inlineData {mimeType, data(base64)}

Free AI Studio keys work within daily quota:
get one at https://aistudio.google.com/apikey
"""
from __future__ import annotations

import base64

import httpx

from ..config import settings


async def generate_image(
    prompt: str, api_key: str = "", *, _transport: httpx.AsyncBaseTransport | None = None
) -> tuple[bytes, str]:
    """Generate one 16:9 image; returns (bytes, ext)."""
    key = api_key or settings.GEMINI_API_KEY
    if not key:
        raise RuntimeError(
            "GEMINI_API_KEY is not set (free key: https://aistudio.google.com/apikey)"
        )
    model = settings.GEMINI_IMAGE_MODEL or "gemini-2.5-flash-image"
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseModalities": ["IMAGE"],
            "imageConfig": {"aspectRatio": "16:9"},
        },
    }
    async with httpx.AsyncClient(timeout=180, transport=_transport) as client:
        resp = await client.post(url, params={"key": key}, json=payload)
        if resp.status_code != 200:
            raise RuntimeError(f"Gemini image failed ({resp.status_code}): {resp.text[:300]}")
        data = resp.json()

    for cand in data.get("candidates", []):
        for part in (cand.get("content") or {}).get("parts", []):
            inline = part.get("inlineData") or part.get("inline_data")
            if inline and inline.get("data"):
                mime = (inline.get("mimeType") or inline.get("mime_type") or "image/png").lower()
                ext = ".png" if "png" in mime else ".jpg"
                return base64.b64decode(inline["data"]), ext
    raise RuntimeError(f"Gemini returned no image: {str(data)[:200]}")
