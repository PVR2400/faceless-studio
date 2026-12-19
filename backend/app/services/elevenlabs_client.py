"""ElevenLabs SDK client, built from ELEVENLABS_API_KEY in settings (server-side only).

The web-series voices still go through the lightweight HTTP calls in elevenlabs_tts.py;
use this client for new ElevenLabs features.
"""
from functools import lru_cache

from app.config import settings


@lru_cache(maxsize=1)
def get_client():
    """Return a shared ElevenLabs client. Raises RuntimeError if the key is not set."""
    if not settings.ELEVENLABS_API_KEY:
        raise RuntimeError("ELEVENLABS_API_KEY is not set")
    from elevenlabs.client import ElevenLabs  # imported lazily so the app starts without the SDK

    return ElevenLabs(api_key=settings.ELEVENLABS_API_KEY)
