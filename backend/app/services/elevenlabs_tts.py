"""ElevenLabs text-to-speech for web series characters (acted lines).

POST https://api.elevenlabs.io/v1/text-to-speech/{voice_id}?output_format=pcm_24000
header xi-api-key, body {text, model_id, language_code}. Eleven v3 (default)
speaks Telugu and English and performs inline audio tags such as
"[laughs]", "[whispers]", "[angry]". Raw PCM is wrapped into a WAV here so the
rest of the pipeline (durations, concat) works as with Sarvam.

Voices come from the user's own account (GET /v2/voices) — ElevenLabs is
replacing its default voices, so nothing is hard-coded.
"""
from __future__ import annotations

import io
import re
import wave

import httpx

from app.config import settings

API = "https://api.elevenlabs.io"
RATE = 24000
MAX_CHARS = 4500  # eleven_v3 limit is 5,000 per request
PROVIDER_PREFIX = "elevenlabs:"

TAG_RE = re.compile(r"\[[^\[\]]{1,40}\]")

# Emotion of a line -> the audio tag that opens it (the script may add more inline).
EMOTION_TAG = {
    "angry": "[angry]", "rude": "[annoyed]", "shout": "[shouting]", "annoyed": "[annoyed]",
    "happy": "[happily]", "laugh": "[laughs]", "excited": "[excited]", "romantic": "[softly, lovingly]",
    "teasing": "[mischievously]", "proud": "[proudly]", "sad": "[sad]", "crying": "[crying]",
    "scared": "[scared]", "shocked": "[gasps]", "nervous": "[nervously]", "whisper": "[whispers]",
    "evil": "[menacing, low voice]", "serious": "[seriously]", "sarcastic": "[sarcastic]",
}


class ElevenLabsError(RuntimeError):
    """Account/auth/credit problems — retrying won't help."""


def strip_tags(text: str) -> str:
    """Text without [audio tags] (for subtitles, on-screen lines and Sarvam)."""
    return " ".join(TAG_RE.sub(" ", text or "").split())


def acted_text(text: str, emotion: str | None) -> str:
    """The line as ElevenLabs should perform it: an opening emotion tag unless
    the line already starts with one."""
    t = " ".join((text or "").split())
    tag = EMOTION_TAG.get((emotion or "").lower().strip())
    if tag and not t.startswith("["):
        t = f"{tag} {t}"
    return t


def is_elevenlabs(model: str | None) -> bool:
    return bool(model) and str(model).startswith(PROVIDER_PREFIX)


SARVAM_MODELS = ("bulbul:v3", "bulbul:v4-flash")
_EL_MODEL_RE = re.compile(r"elevenlabs:[a-z0-9_]{1,40}")
_EL_VOICE_RE = re.compile(r"[A-Za-z0-9]{1,60}")


def tts_model_ok(model: str | None) -> bool:
    """A per-scene voice model the editor may save: empty (inherit), Sarvam, or elevenlabs:<model>."""
    return not model or model in SARVAM_MODELS or bool(_EL_MODEL_RE.fullmatch(str(model)))


def clean_voice_id(voice_id, model: str | None) -> str | None:
    """Sarvam speaker names are lowercase; ElevenLabs voice ids are case-sensitive
    and must be kept exactly. Raises ValueError on a malformed ElevenLabs id."""
    v = str(voice_id or "").strip()
    if not v:
        return None
    if is_elevenlabs(model):
        if not _EL_VOICE_RE.fullmatch(v):
            raise ValueError("ElevenLabs voice id must be letters and digits only")
        return v
    return v.lower()


def model_id(model: str | None) -> str:
    m = str(model or "")[len(PROVIDER_PREFIX):] if is_elevenlabs(model) else ""
    return m or settings.ELEVENLABS_MODEL or "eleven_v3"


def _pcm_to_wav(pcm: bytes) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(RATE)
        wf.writeframes(pcm[: len(pcm) - (len(pcm) % 2)])
    return out.getvalue()


def _error(resp: httpx.Response) -> Exception:
    try:
        d = resp.json().get("detail")
        msg = d.get("message") if isinstance(d, dict) else str(d)
    except Exception:
        msg = resp.text[:300]
    text = f"ElevenLabs {resp.status_code}: {msg}"
    if resp.status_code in (401, 402, 403):
        return ElevenLabsError(text + (" — top up ElevenLabs credits" if resp.status_code == 402 else
                                       " — check ELEVENLABS_API_KEY"))
    return RuntimeError(text)


def _key(api_key: str = "") -> str:
    key = api_key or settings.ELEVENLABS_API_KEY
    if not key:
        raise ElevenLabsError("ELEVENLABS_API_KEY is not set (Railway → api and worker variables)")
    return key


def _chunks(text: str) -> list[str]:
    if len(text) <= MAX_CHARS:
        return [text]
    parts, cur = [], ""
    for sent in re.split(r"(?<=[.!?।])\s+", text):
        if cur and len(cur) + len(sent) + 1 > MAX_CHARS:
            parts.append(cur)
            cur = ""
        cur = f"{cur} {sent}".strip()
    if cur:
        parts.append(cur)
    return [p[:MAX_CHARS] for p in parts]


async def synthesize(text: str, voice_id: str, language: str = "te-IN", model: str | None = None,
                     api_key: str = "", _transport: httpx.AsyncBaseTransport | None = None) -> bytes:
    """One acted line -> WAV bytes (24 kHz mono)."""
    if not voice_id:
        raise ValueError("No ElevenLabs voice chosen for this character")
    text = " ".join((text or "").split())
    if not strip_tags(text):
        raise ValueError("Nothing to synthesize (empty line)")
    lang = "en" if (language or "").startswith("en") else "te"
    pcm = b""
    async with httpx.AsyncClient(timeout=180, transport=_transport) as client:
        for chunk in _chunks(text):
            resp = await client.post(
                f"{API}/v1/text-to-speech/{voice_id}",
                params={"output_format": f"pcm_{RATE}"},
                headers={"xi-api-key": _key(api_key), "Content-Type": "application/json"},
                json={"text": chunk, "model_id": model_id(model), "language_code": lang},
            )
            if resp.status_code != 200:
                raise _error(resp)
            pcm += resp.content
    if not pcm:
        raise RuntimeError("ElevenLabs returned no audio")
    return _pcm_to_wav(pcm)


async def list_voices(api_key: str = "", _transport: httpx.AsyncBaseTransport | None = None) -> list[dict]:
    """The account's usable voices: [{id, name, gender, age, accent, use}]."""
    out: list[dict] = []
    token = None
    async with httpx.AsyncClient(timeout=60, transport=_transport) as client:
        for _ in range(5):
            params = {"page_size": 100, **({"next_page_token": token} if token else {})}
            resp = await client.get(f"{API}/v2/voices", params=params, headers={"xi-api-key": _key(api_key)})
            if resp.status_code != 200:
                raise _error(resp)
            data = resp.json()
            for v in data.get("voices") or []:
                lab = {str(k).lower(): str(val).lower() for k, val in (v.get("labels") or {}).items()}
                out.append({"id": v.get("voice_id"), "name": v.get("name") or "", "gender": lab.get("gender", ""),
                            "age": lab.get("age", ""), "accent": lab.get("accent", ""),
                            "use": lab.get("use_case") or lab.get("use case") or lab.get("description", "")})
            token = data.get("next_page_token")
            if not data.get("has_more") or not token:
                break
    return [v for v in out if v["id"]]
