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


class SarvamAccountError(RuntimeError):
    """Out of credits / bad key — retrying won't help, the user must act."""


def sarvam_error(status: int, body: str) -> RuntimeError:
    low = (body or "").lower()
    if status == 402 or "insufficient_quota" in low or "no credits" in low:
        return SarvamAccountError(
            "Sarvam has no credits left — top up at dashboard.sarvam.ai (Billing), then click "
            "Generate voice again. Scenes already voiced are kept."
        )
    if status in (401, 403):
        return SarvamAccountError(
            f"Sarvam rejected the API key ({status}) — check SARVAM_API_KEY on the Railway api and worker services."
        )
    return RuntimeError(f"Sarvam TTS failed ({status}): {(body or '')[:300]}")
DEFAULT_SPEAKER = "shubh"  # bulbul:v3 default per docs
MAX_CHARS = 2500

_SENTENCE_END = re.compile(r"(?<=[.!?।])\s+")

# ---- Telugu number localization -------------------------------------------------
# Sarvam expands digit strings as cardinal counts, so the year 1983 comes out
# "oka veyyi thommidi vandala..." instead of the year style "panthommidi
# vandala...". Rewrite standalone numbers in Telugu narration as Telugu words
# BEFORE synthesis (stored script text is untouched): years 1000-1999 use the
# "<19> hundred <83>" style, everything else uses cardinal words (Indian
# numbering: వేయి/లక్ష/కోటి). Decimals and leading-zero codes are left alone.
_ONES_TE = {0: "సున్నా", 1: "ఒక", 2: "రెండు", 3: "మూడు", 4: "నాలుగు",
            5: "ఐదు", 6: "ఆరు", 7: "ఏడు", 8: "ఎనిమిది", 9: "తొమ్మిది"}
_TEEN_TE = {10: "పది", 11: "పదకొండు", 12: "పన్నెండు", 13: "పదమూడు", 14: "పద్నాలుగు",
            15: "పదిహేను", 16: "పదహారు", 17: "పదిహేడు", 18: "పద్దెనిమిది", 19: "పంతొమ్మిది"}
_TENS_TE = {2: "ఇరవై", 3: "ముప్పై", 4: "నలభై", 5: "యాభై", 6: "అరవై",
            7: "డెబ్బై", 8: "ఎనభై", 9: "తొంభై"}
_NUMBER_RE = re.compile(r"(?<!\d)(?<!\.)(\d{1,3}(?:,\d{2,3})+|\d+)(?!\d)(?!\.\d)(\s*%)?")


def _telugu_under_100(n: int) -> str:
    if n < 10:
        return _ONES_TE[n]
    if n < 20:
        return _TEEN_TE[n]
    tens, rem = divmod(n, 10)
    return _TENS_TE[tens] + (f" {_ONES_TE[rem]}" if rem else "")


def telugu_number_words(n: int) -> str:
    """Cardinal words, Indian grouping. n must be < 10^9."""
    if n == 0:
        return _ONES_TE[0]
    parts: list[str] = []
    crore, rem = divmod(n, 10**7)
    lakh, rem = divmod(rem, 10**5)
    thou, rem = divmod(rem, 10**3)
    hund, last = divmod(rem, 100)
    if crore:
        parts.append(_telugu_under_100(crore) + (" కోటి" if crore == 1 else " కోట్లు"))
    if lakh:
        parts.append(_telugu_under_100(lakh) + (" లక్ష" if lakh == 1 else " లక్షల"))
    if thou:
        parts.append(_telugu_under_100(thou) + (" వేయి" if thou == 1 else " వేలు"))
    if hund:
        parts.append("వంద" if hund == 1 else f"{_ONES_TE[hund]} వందల")
    if last:
        parts.append(_telugu_under_100(last))
    return " ".join(parts)


def _telugu_year_words(n: int) -> str:
    """Year style for 1000-1999: 1983 -> 'panthommidi vandala yanabhai moodu'."""
    hi, lo = divmod(n, 100)
    out = f"{_telugu_under_100(hi)} వందల"
    return f"{out} {_telugu_under_100(lo)}" if lo else out


def localize_numbers(text: str, language: str = "te-IN") -> str:
    """Rewrite standalone numbers as Telugu words (te-* languages only)."""
    if not text or not (language or "").lower().startswith("te"):
        return text

    def repl(m: re.Match) -> str:
        raw = m.group(1)
        digits = raw.replace(",", "")
        if len(digits) > 1 and digits.startswith("0"):
            return m.group(0)  # codes / leading zeros: leave digits alone
        try:
            n = int(digits)
        except ValueError:
            return m.group(0)
        if n >= 10**9:
            return m.group(0)
        if 1000 <= n <= 1999 and "," not in raw:
            words = _telugu_year_words(n)
        else:
            words = telugu_number_words(n)
        return words + (" శాతం" if m.group(2) else "")

    return _NUMBER_RE.sub(repl, text)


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

    chunks = split_text(localize_numbers(text, language))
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
                raise sarvam_error(resp.status_code, resp.text)
            data = resp.json()
            items = data.get("audios") or []
            if not items:
                raise RuntimeError(f"Sarvam TTS returned no audio: {str(data)[:200]}")
            audios.append(base64.b64decode(items[0]))

    return concat_wavs(audios)
