"""Sarvam TTS text splitting + WAV helpers (unit, no network)."""
import io
import math
import struct
import wave

from app.services.sarvam_tts import concat_wavs, split_text, wav_duration


def make_wav(seconds: float = 0.6, rate: int = 22050) -> bytes:
    buf = io.BytesIO()
    frames = b"".join(
        struct.pack("<h", int(9000 * math.sin(2 * math.pi * 440 * i / rate)))
        for i in range(int(seconds * rate))
    )
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(frames)
    return buf.getvalue()


def test_split_empty():
    assert split_text("") == []
    assert split_text("   ") == []


def test_split_short_unchanged():
    assert split_text("Hello. World!") == ["Hello. World!"]


def test_split_packs_sentences_under_limit():
    text = " ".join(f"Sentence number {i} is here." for i in range(400))
    chunks = split_text(text)
    assert len(chunks) >= 2
    assert all(len(c) <= 2500 for c in chunks)
    # No content lost (modulo whitespace normalization)
    assert "Sentence number 399" in chunks[-1]


def test_split_hard_splits_long_sentence():
    chunks = split_text("word " * 2000, max_chars=2500)
    assert chunks and all(len(c) <= 2500 for c in chunks)


def test_synthesize_autocorrects_speaker_model_mismatch():
    import base64
    import json

    import httpx

    from app.services.sarvam_tts import synthesize

    seen = {}

    def handler(request):
        seen.update(json.loads(request.content))
        return httpx.Response(
            200, json={"audios": [base64.b64encode(make_wav(0.1)).decode()]}
        )

    # v4 persona sent with v3 model (the production bug) -> corrected to v4
    import asyncio

    asyncio.run(
        synthesize("hello", api_key="k", voice_id="roopa_hi_narration",
                   model="bulbul:v3", _transport=httpx.MockTransport(handler))
    )
    assert seen["model"] == "bulbul:v4-flash" and seen["speaker"] == "roopa_hi_narration"

    # plain v3 voice sent with v4 model -> corrected to v3
    asyncio.run(
        synthesize("hello", api_key="k", voice_id="priya",
                   model="bulbul:v4-flash", _transport=httpx.MockTransport(handler))
    )
    assert seen["model"] == "bulbul:v3" and seen["speaker"] == "priya"

    # no voice + v4 model -> v4 default persona
    asyncio.run(
        synthesize("hello", api_key="k", model="bulbul:v4-flash",
                   _transport=httpx.MockTransport(handler))
    )
    assert seen["model"] == "bulbul:v4-flash" and seen["speaker"] == "shubh_enhi_ads"


def test_concat_and_duration():
    joined = concat_wavs([make_wav(0.2), make_wav(0.3)])
    assert abs(wav_duration(joined) - 0.5) < 0.02
    single = make_wav(0.2)
    assert concat_wavs([single]) == single
