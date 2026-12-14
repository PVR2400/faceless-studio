"""fal.ai image/video generation client (Phase 1 milestone 5.5).

Uses fal's async queue API (submit -> poll -> result), which handles both
fast image models and slow video models uniformly:
  POST https://queue.fal.run/{model}            (Authorization: Key <key>)
  GET  {status_url}  until status == COMPLETED
  GET  {response_url} -> result JSON

Defaults: image `fal-ai/flux/schnell` (~$0.003/img), video
`fal-ai/minimax/video-01` (~$0.28+/clip — use sparingly).
Override via FAL_IMAGE_MODEL / FAL_VIDEO_MODEL env vars.
"""
from __future__ import annotations

import asyncio
from pathlib import Path
from urllib.parse import urlparse

import httpx

from ..config import settings

QUEUE_BASE = "https://queue.fal.run"


async def _submit_and_poll(
    client: httpx.AsyncClient,
    model: str,
    payload: dict,
    *,
    timeout_s: float,
    poll_s: float,
) -> dict:
    submit = await client.post(f"{QUEUE_BASE}/{model}", json=payload)
    if submit.status_code not in (200, 201):
        raise RuntimeError(f"fal submit failed ({submit.status_code}): {submit.text[:300]}")
    data = submit.json()
    request_id = data.get("request_id")
    if not request_id:
        raise RuntimeError(f"fal submit returned no request_id: {str(data)[:200]}")
    status_url = data.get("status_url") or f"{QUEUE_BASE}/{model}/requests/{request_id}/status"
    response_url = data.get("response_url") or f"{QUEUE_BASE}/{model}/requests/{request_id}"

    waited = 0.0
    while True:
        st = await client.get(status_url)
        if st.status_code != 200:
            raise RuntimeError(f"fal status check failed ({st.status_code}): {st.text[:200]}")
        status = (st.json() or {}).get("status", "")
        if status == "COMPLETED":
            break
        if status in ("ERROR", "FAILED"):
            raise RuntimeError(f"fal generation failed for {model}: {st.text[:300]}")
        if waited >= timeout_s:
            raise RuntimeError(f"fal generation timed out after {timeout_s:.0f}s (model={model})")
        await asyncio.sleep(poll_s)
        waited += poll_s

    res = await client.get(response_url)
    if res.status_code != 200:
        raise RuntimeError(f"fal result fetch failed ({res.status_code}): {res.text[:200]}")
    return res.json()


def _extract_url(result: dict) -> str | None:
    video = result.get("video")
    if isinstance(video, dict) and video.get("url"):
        return video["url"]
    images = result.get("images") or []
    if images and isinstance(images[0], dict):
        return images[0].get("url")
    return result.get("url")


async def _download(client: httpx.AsyncClient, url: str, default_ext: str) -> tuple[bytes, str]:
    resp = await client.get(url)
    if resp.status_code != 200:
        raise RuntimeError(f"fal download failed ({resp.status_code})")
    ext = Path(urlparse(url).path).suffix.lower()
    if ext not in {".jpg", ".jpeg", ".png", ".webp", ".mp4", ".mov", ".webm"}:
        ext = default_ext
    return resp.content, ext


def _client(api_key: str, transport) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=180,
        transport=transport,
        headers={"Authorization": f"Key {api_key}"},
    )


async def generate_image(
    prompt: str, api_key: str = "", *, _transport: httpx.AsyncBaseTransport | None = None
) -> tuple[bytes, str]:
    """Generate one landscape image; returns (bytes, ext)."""
    key = api_key or settings.FAL_API_KEY
    if not key:
        raise RuntimeError("FAL_API_KEY is not set")
    model = settings.FAL_IMAGE_MODEL or "fal-ai/flux/dev"
    payload: dict = {"prompt": prompt, "image_size": "landscape_16_9", "num_images": 1}
    if "flux" in model:
        # schnell is distilled for 4 steps; full dev/pro models need ~28 for detail.
        payload["num_inference_steps"] = 4 if "schnell" in model else 28
    async with _client(key, _transport) as client:
        result = await _submit_and_poll(
            client,
            model,
            payload,
            timeout_s=300,
            poll_s=2,
        )
        url = _extract_url(result)
        if not url:
            raise RuntimeError(f"fal image result has no URL: {str(result)[:200]}")
        return await _download(client, url, ".jpg")


async def generate_video(
    prompt: str, api_key: str = "", *, _transport: httpx.AsyncBaseTransport | None = None
) -> tuple[bytes, str]:
    """Generate one short video clip from a prompt; returns (bytes, ext)."""
    key = api_key or settings.FAL_API_KEY
    if not key:
        raise RuntimeError("FAL_API_KEY is not set")
    model = settings.FAL_VIDEO_MODEL or "fal-ai/minimax/video-01"
    async with _client(key, _transport) as client:
        result = await _submit_and_poll(
            client,
            model,
            {"prompt": prompt},
            timeout_s=900,
            poll_s=5,
        )
        url = _extract_url(result)
        if not url:
            raise RuntimeError(f"fal video result has no URL: {str(result)[:200]}")
        return await _download(client, url, ".mp4")
