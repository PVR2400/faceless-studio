"""Replicate: character shots (face kept from the portrait) and talking clips.

HTTP: POST https://api.replicate.com/v1/models/{owner}/{name}/predictions
(Authorization: Bearer TOKEN, Prefer: wait=60, body {"input": {...}}), then
poll GET /v1/predictions/{id} until status is succeeded / failed / canceled.
Inputs take HTTPS URLs (we pass short-lived signed R2 links). Outputs are
HTTPS file URLs that need the same Authorization header and are deleted
after an hour — download them right away.

Input field names differ per model, so they are read from the model's own
schema (GET /v1/models/{owner}/{name} → latest_version.openapi_schema)
instead of being hard-coded.
"""
from __future__ import annotations

import asyncio
import time

import httpx

from app.config import settings

API = "https://api.replicate.com/v1"
TERMINAL = {"succeeded", "failed", "canceled"}

_schema_cache: dict[str, dict] = {}
_TRANSPORT: httpx.AsyncBaseTransport | None = None  # tests plug a mock transport in here
POLL_SECONDS = 4.0
NEGATIVE_TALK = ("subtitles, captions, text, watermark, logo, titles, frames, scene change, camera cut, "
                 "extra people, distorted face, blurry, low quality")


class ReplicateError(RuntimeError):
    """Auth / billing problems — retrying won't help."""


def _token() -> str:
    if not settings.REPLICATE_API_TOKEN:
        raise ReplicateError("REPLICATE_API_TOKEN is not set (Railway → worker variables)")
    return settings.REPLICATE_API_TOKEN


def _headers(extra: dict | None = None) -> dict:
    return {"Authorization": f"Bearer {_token()}", "Content-Type": "application/json", **(extra or {})}


def _raise(resp: httpx.Response, what: str):
    try:
        body = resp.json()
        msg = body.get("detail") or body.get("title") or str(body)
    except Exception:
        msg = resp.text[:300]
    text = f"Replicate {what} {resp.status_code}: {str(msg)[:300]}"
    if resp.status_code in (401, 402, 403):
        raise ReplicateError(text + (" — add billing/credit on replicate.com" if resp.status_code == 402 else ""))
    raise RuntimeError(text)


THROTTLE_WAIT_MAX = 600.0  # seconds one request may spend waiting out 429s


def _retry_after(resp: httpx.Response, attempt: int) -> float:
    """Seconds Replicate asks us to wait (header or JSON retry_after), else backoff."""
    raw = resp.headers.get("retry-after")
    if raw is None:
        try:
            raw = (resp.json() or {}).get("retry_after")
        except Exception:
            raw = None
    try:
        return max(1.0, min(60.0, float(raw)))
    except (TypeError, ValueError):
        return min(30.0, 2.0 * (attempt + 1))


async def _send(client: httpx.AsyncClient, method: str, url: str, **kw) -> httpx.Response:
    """One Replicate call that waits out throttling (429). New / low-credit
    accounts may only start ~1 prediction at a time; without this every
    request after the first failed and those lines quietly became pictures."""
    waited, attempt = 0.0, 0
    while True:
        resp = await client.request(method, url, **kw)
        if resp.status_code != 429 or waited >= THROTTLE_WAIT_MAX:
            return resp
        pause = _retry_after(resp, attempt)
        await asyncio.sleep(pause)
        waited += pause
        attempt += 1


def _resolve(schema: dict, prop: dict) -> dict:
    """Follow allOf/$ref (Replicate puts enums in components.schemas)."""
    for ref_holder in [prop, *(prop.get("allOf") or [])]:
        ref = ref_holder.get("$ref") if isinstance(ref_holder, dict) else None
        if ref and ref.startswith("#/components/schemas/"):
            target = schema.get("components", {}).get("schemas", {}).get(ref.rsplit("/", 1)[-1], {})
            return {**target, **{k: v for k, v in prop.items() if k not in ("allOf", "$ref")}}
    return prop


def input_fields(openapi: dict) -> dict[str, dict]:
    props = openapi.get("components", {}).get("schemas", {}).get("Input", {}).get("properties", {}) or {}
    return {k: _resolve(openapi, v) for k, v in props.items()}


def pick_field(fields: dict[str, dict], *words: str, uri: bool | None = None, exclude: tuple = ()) -> str | None:
    """First input name containing one of `words` (in that priority order)."""
    for w in words:
        for name, p in fields.items():
            if name in exclude or w not in name.lower():
                continue
            is_uri = p.get("format") == "uri" or (p.get("type") == "array" and
                                                   (p.get("items") or {}).get("format") == "uri")
            if uri is True and not is_uri:
                continue
            return name
    return None


def pick_enum(prop: dict | None, *wants: str) -> str | None:
    vals = [str(v) for v in (prop or {}).get("enum") or []]
    for w in wants:
        for v in vals:
            if w in v.lower():
                return v
    return None


def _as_input(fields: dict, name: str, url: str):
    return [url] if (fields.get(name) or {}).get("type") == "array" else url


async def model_schema(model: str, client: httpx.AsyncClient) -> dict:
    if model in _schema_cache:
        return _schema_cache[model]
    resp = await _send(client, "GET", f"{API}/models/{model}", headers=_headers())
    if resp.status_code != 200:
        _raise(resp, f"model {model}")
    data = resp.json()
    lv = data.get("latest_version") or {}
    info = {"version": lv.get("id"), "openapi": lv.get("openapi_schema") or {}}
    _schema_cache[model] = info
    return info


async def run(model: str, inputs: dict, client: httpx.AsyncClient, timeout: float = 900) -> object:
    """Create a prediction and wait for its output."""
    resp = await _send(client, "POST", f"{API}/models/{model}/predictions", headers=_headers({"Prefer": "wait=60"}),
                       json={"input": inputs})
    if resp.status_code == 404:  # community model: needs the version endpoint
        info = await model_schema(model, client)
        resp = await _send(client, "POST", f"{API}/predictions", headers=_headers({"Prefer": "wait=60"}),
                           json={"version": info["version"], "input": inputs})
    if resp.status_code not in (200, 201, 202):
        _raise(resp, f"run {model}")
    pred = resp.json()
    t0 = time.monotonic()
    while pred.get("status") not in TERMINAL:
        if time.monotonic() - t0 > timeout:
            raise RuntimeError(f"Replicate {model} timed out after {int(timeout)} s")
        await asyncio.sleep(POLL_SECONDS)
        url = (pred.get("urls") or {}).get("get") or f"{API}/predictions/{pred['id']}"
        r = await _send(client, "GET", url, headers=_headers())
        if r.status_code != 200:
            _raise(r, "poll")
        pred = r.json()
    if pred["status"] != "succeeded":
        raise RuntimeError(f"Replicate {model} {pred['status']}: {str(pred.get('error'))[:300]}")
    return pred.get("output")


def first_url(output) -> str:
    if isinstance(output, str):
        return output
    if isinstance(output, list) and output:
        return first_url(output[0])
    if isinstance(output, dict):
        for v in output.values():
            try:
                return first_url(v)
            except ValueError:
                continue
    raise ValueError(f"Replicate returned no file: {str(output)[:200]}")


async def download(url: str, client: httpx.AsyncClient) -> bytes:
    r = await _send(client, "GET", url, headers={"Authorization": f"Bearer {_token()}"}, follow_redirects=True)
    if r.status_code != 200 or not r.content:
        raise RuntimeError(f"Could not download Replicate output ({r.status_code})")
    return r.content


async def character_shot(portrait_url: str, prompt: str, seed: int | None = None) -> bytes:
    """A 16:9 picture of the character (face from their portrait) in the scene."""
    model = settings.REPLICATE_SHOT_MODEL
    async with httpx.AsyncClient(timeout=180, transport=_TRANSPORT) as client:
        fields = input_fields((await model_schema(model, client))["openapi"])
        img = pick_field(fields, "input_image", "image", "reference", uri=True)
        if not img:
            raise RuntimeError(f"{model} takes no reference image")
        inputs = {pick_field(fields, "prompt") or "prompt": prompt, img: _as_input(fields, img, portrait_url)}
        ar = pick_field(fields, "aspect_ratio", "aspect")
        if ar:
            inputs[ar] = pick_enum(fields[ar], "16:9") or "16:9"
        if seed is not None and "seed" in fields:
            inputs["seed"] = int(seed)
        fmt = pick_field(fields, "output_format")
        if fmt and pick_enum(fields[fmt], "jpg", "png"):
            inputs[fmt] = pick_enum(fields[fmt], "jpg", "png")
        out = await run(model, inputs, client, timeout=300)
        return await download(first_url(out), client)


async def talking_clip(image_url: str, audio_url: str, motion_prompt: str) -> bytes:
    """Lip-synced MP4 of the person in `image_url` speaking `audio_url`."""
    model = settings.REPLICATE_AVATAR_MODEL
    async with httpx.AsyncClient(timeout=180, transport=_TRANSPORT) as client:
        fields = input_fields((await model_schema(model, client))["openapi"])
        aud = pick_field(fields, "audio", uri=True)
        img = pick_field(fields, "image", "portrait", "face", "start", uri=True, exclude=(aud,) if aud else ())
        if not (aud and img):
            raise RuntimeError(f"{model} needs an image and an audio input (found {sorted(fields)})")
        inputs = {img: _as_input(fields, img, image_url), aud: _as_input(fields, aud, audio_url)}
        mp = pick_field(fields, "video_prompt", "motion", "prompt", exclude=(img, aud))
        if mp and (fields[mp].get("type") in (None, "string")):
            inputs[mp] = motion_prompt
        if "negative_prompt" in fields and fields["negative_prompt"].get("type") in (None, "string"):
            # our own subtitles/name go on top — the clip must stay clean and in one place
            inputs["negative_prompt"] = NEGATIVE_TALK
        res = pick_field(fields, "resolution")
        if res and pick_enum(fields[res], "720"):
            inputs[res] = pick_enum(fields[res], "720")
        out = await run(model, inputs, client, timeout=1200)
        return await download(first_url(out), client)
