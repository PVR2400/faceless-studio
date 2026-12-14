"""Sarvam TTS text splitting + WAV helpers (unit, no network)."""
import io
import math
import struct
import wave

from app.services.sarvam_tts import (
    concat_wavs,
    localize_numbers,
    split_text,
    telugu_number_words,
    wav_duration,
)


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


def test_telugu_year_style():
    # The reported bug: 1983 must read as a year, not a cardinal count.
    assert "పంతొమ్మిది వందల ఎనభై మూడు" in localize_numbers("ఈ ఘటన 1983 లో జరిగింది.", "te-IN")
    assert "పద్దెనిమిది వందల యాభై" in localize_numbers("in 1850 నాటి", "te-IN")
    assert localize_numbers("1900 లో", "te-IN") == "పంతొమ్మిది వందల లో"


def test_telugu_cardinal_numbers():
    assert telugu_number_words(0) == "సున్నా"
    assert telugu_number_words(42) == "నలభై రెండు"
    assert telugu_number_words(100) == "వంద"
    assert telugu_number_words(115) == "వంద పదిహేను"
    assert telugu_number_words(2008) == "రెండు వేలు ఎనిమిది"
    assert telugu_number_words(100000) == "ఒక లక్ష"
    assert telugu_number_words(1234567) == "పన్నెండు లక్షల ముప్పై నాలుగు వేలు ఐదు వందల అరవై ఏడు"


def test_localize_commas_percent_and_guards():
    assert localize_numbers("జనాభా 1,00,000 ఉంది", "te-IN") == "జనాభా ఒక లక్ష ఉంది"
    assert localize_numbers("వడ్డీ 50% పెరిగింది", "te-IN") == "వడ్డీ యాభై శాతం పెరిగింది"
    # decimals untouched, leading-zero codes untouched, English untouched
    assert localize_numbers("విలువ 3.14 ఉంది", "te-IN") == "విలువ 3.14 ఉంది"
    assert localize_numbers("కోడ్ 007 ఉంది", "te-IN") == "కోడ్ 007 ఉంది"
    assert localize_numbers("In 1983 it happened", "en-IN") == "In 1983 it happened"
    # comma after a year (sentence punctuation) still converts the year
    assert "పంతొమ్మిది వందల ఎనభై మూడు," in localize_numbers("1983, ఆ సంవత్సరం...", "te-IN")
