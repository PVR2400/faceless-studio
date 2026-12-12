"""Sarvam TTS client — Bulbul v3 via REST (Phase 1 milestone 4).

Docs: https://docs.sarvam.ai/api-reference/text-to-speech/convert
POST https://api.sarvam.ai/text-to-speech   (header: api-subscription-key)
Body: {"text": <=2500 chars, "language_code": "te-IN", "model": "bulbul:v3",
       "speaker": "<lowercase voice id>"}
Resp: {"request_id": ..., "audios": ["<base64 WAV>"]}
"""
from __future__ import annotations

import base64
import io
import re
import wave

import httpx

from ..config import settings

API_URL = "https://api.sarvam.ai/text-to-speech"
DEFAULT_SPEAKER = "shubh"  # bulbul:v3 default per docs
MAX_CHARS = 2500

_SENTENCE_END = re.compile(r"(?<=[.!?।])\s+")


def split_text(text: str, max_chars: int = MAX_CHARS) -> list[str]:
    """Split narration into <=max_chars chunks on sentence boundaries.

    Very long single sentences are hard-split by words (then by characters).
    """
    text = " ".join(text.split()).strip()
    if not text:
        return []
    if len(text) <= max_chars:
        return [text]

    sentences = _SENTENCE_END.split(text)
    chunks: list[str] = []
    current = ""

    def flush() -> None:
        nonlocal current
        if current:
            chunks.append(current)
            current = ""

    def add_piece(piece: str) -> None:
        nonlocal current
        piece = piece.strip()
        if not piece:
            return
        if len(current) + len(piece) + 1 > max_chars:
            flush()
        current = f"{current} {piece}".strip() if current else piece

    for sentence in sentences:
        if len(sentence) <= max_chars:
            add_piece(sentence)
            continue
        # Over-long sentence: split by words, packing greedily.
        buf = ""
        for word in sentence.split():
            if len(word) > max_chars:
                if buf:
                    add_piece(buf)
                    buf = ""
                for i in range(0, len(word), max_chars):
                    add_piece(word[i : i + max_chars])
            elif len(buf) + len(word) + 1 > max_chars:
                add_piece(buf)
                buf = word
            else:
                buf = f"{buf} {word}".strip()
        if buf:
            add_piece(buf)

    flush()
    return [c for c in chunks if c.strip()]


def concat_wavs(parts: list[bytes]) -> bytes:
    """Concatenate WAV byte strings (identical params) into one WAV."""
    if len(parts) == 1:
        return parts[0]
    params = None
    frames: list[bytes] = []
    for part in parts:
        with wave.open(io.BytesIO(part), "rb") as wf:
            if params is None:
                params = wf.getparams()
            frames.append(wf.readframes(wf.getnframes()))
    out = io.BytesIO()
    with wave.open(out, "wb") as wf:
        wf.setparams(params)
        for f in frames:
            wf.writeframes(f)
    return out.getvalue()


def wav_duration(data: bytes) -> float:
    with wave.open(io.BytesIO(data), "rb") as wf:
        return wf.getnframes() / float(wf.getframerate() or 22050)


async def synthesize(
    text: str,
    api_key: str = "",
    language: str = "te-IN",
    voice_id: str | None = None,
    model: str | None = None,
    pace: float = 1.0,
    temperature: float | None = None,
    _transport: httpx.AsyncBaseTransport | None = None,
) -> bytes:
    """Synthesize `text` to a single WAV (handles >2500-char splitting)."""
    key = api_key or settings.SARVAM_API_KEY
    if not key:
        raise RuntimeError("SARVAM_API_KEY is not set")

    chunks = split_text(text)
    if not chunks:
        raise ValueError("Nothing to synthesize (empty narration)")

    # Auto-correct speaker/model mismatches (v3 ids are plain names,
    # v4 personas contain underscores): a mismatched combo is a hard 400
    # from Sarvam, so normalize to the speaker's native model.
    eff_model = model or settings.SARVAM_MODEL or "bulbul:v3"
    speaker = (voice_id or "").strip().lower()
    if speaker:
        eff_model = "bulbul:v4-flash" if "_" in speaker else "bulbul:v3"
    else:
        speaker = "shubh_enhi_ads" if eff_model == "bulbul:v4-flash" else DEFAULT_SPEAKER

    base_payload = {
        "language_code": language,
        "model": eff_model,
        "speaker": speaker,
        "pace": pace,
        "speech_sample_rate": settings.SARVAM_SAMPLE_RATE,
        "enable_preprocessing": settings.SARVAM_ENABLE_PREPROCESSING,
    }
    if temperature is not None:
        base_payload["temperature"] = temperature

    audios: list[bytes] = []
    async with httpx.AsyncClient(timeout=120, transport=_transport) as client:
        for chunk in chunks:
            resp = await client.post(
                API_URL,
                json={**base_payload, "text": chunk},
                headers={
                    "api-subscription-key": key,
                    "Content-Type": "application/json",
                },
            )
            if resp.status_code != 200:
                raise RuntimeError(
                    f"Sarvam TTS failed ({resp.status_code}): {resp.text[:300]}"
                )
            data = resp.json()
            items = data.get("audios") or []
            if not items:
                raise RuntimeError(f"Sarvam TTS returned no audio: {str(data)[:200]}")
            audios.append(base64.b64decode(items[0]))

    return concat_wavs(audios)
