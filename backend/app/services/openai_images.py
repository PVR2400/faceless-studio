"""OpenAI image generation client — gpt-image-1 / mini (ChatGPT-grade quality).

POST https://api.openai.com/v1/images/generations
Headers: Authorization: Bearer <OPENAI_API_KEY>
Body: {"model": "gpt-image-1-mini", "prompt": ..., "size": "1536x1024",
       "quality": "medium", "n": 1}
Resp: {"data": [{"b64_json": "..."}]}  (gpt-image models always return PNG b64)

Note: gpt-image excels at photorealism AND correct in-image text
(documents, signage, charts) where Flux-class models garble lettering.
Costs (approx, per image): mini low ~$0.01 / medium ~$0.03 / high ~$0.06;
full gpt-image-1 roughly 2-4x mini depending on quality tier.
"""
from __future__ import annotations

import base64

import httpx

from ..config import settings

# Retired model IDs (OpenAI shut down gpt-image-1-mini / gpt-image-1 /
# dall-e-* in 2026; requests fail with "model does not exist"). Map stale
# configured names to current successors so old Railway env values keep working.
RETIRED_MODEL_MAP = {
    "gpt-image-1-mini": "gpt-image-2.6-flare",
    "gpt-image-1.5": "gpt-image-2.6-flare",
    "chatgpt-image-latest": "gpt-image-2.6-flare",
    "gpt-image-1": "gpt-image-2.5-sunburst",
    "dall-e-3": "gpt-image-2.6-flare",
    "dall-e-2": "gpt-image-2.6-flare",
}


def resolve_model(name: str | None) -> str:
    n = (name or "").strip()
    return RETIRED_MODEL_MAP.get(n, n or "gpt-image-2.6-flare")


async def generate_image(
    prompt: str, api_key: str = "", *, _transport: httpx.AsyncBaseTransport | None = None
) -> tuple[bytes, str]:
    """Generate one landscape image via OpenAI; returns (bytes, ext)."""
    key = api_key or settings.OPENAI_API_KEY
    if not key:
        raise RuntimeError(
            "OPENAI_API_KEY is not set (get one at https://platform.openai.com/api-keys)"
        )
    payload = {
        "model": resolve_model(settings.OPENAI_IMAGE_MODEL),
        "prompt": prompt,
        "size": settings.OPENAI_IMAGE_SIZE or "1536x1024",
        "quality": settings.OPENAI_IMAGE_QUALITY or "medium",
        "n": 1,
    }
    async with httpx.AsyncClient(timeout=300, transport=_transport) as client:
        resp = await client.post(
            "https://api.openai.com/v1/images/generations",
            json=payload,
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
            },
        )
        if resp.status_code != 200:
            detail = ""
            try:
                detail = str(resp.json().get("error", {}).get("message", ""))[:250]
            except Exception:
                detail = resp.text[:250]
            raise RuntimeError(f"OpenAI image failed ({resp.status_code}): {detail}")
        data = resp.json()

    items = data.get("data") or []
    if not items:
        raise RuntimeError(f"OpenAI image returned no data: {str(data)[:200]}")
    item = items[0]
    if item.get("b64_json"):
        return base64.b64decode(item["b64_json"]), ".png"
    if item.get("url"):
        async with httpx.AsyncClient(timeout=120, transport=_transport, follow_redirects=True) as client:
            img = await client.get(item["url"])
            if img.status_code != 200:
                raise RuntimeError(f"OpenAI image download failed ({img.status_code})")
            return img.content, ".png"
    raise RuntimeError(f"OpenAI image result has neither b64_json nor url: {str(data)[:200]}")
