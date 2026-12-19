"""Web series acting: ElevenLabs voices with audio tags, Replicate talking clips."""
import asyncio
import io
import json
import sys
import wave

import httpx
import pytest
from PIL import Image

from app.config import settings
from app.services import elevenlabs_tts as el
from app.services import replicate_client as rc
from app.services import series as S
from app.services.lesson_slides import normalize_lesson

sys.path.insert(0, "tests")
from test_series import SPEC  # noqa: E402

SCRIPT = {
    "title": "T", "cold_open": "Previously...", "thumb_text": "X",
    "scenes": [{"place": "Office", "place_prompt": "modern IT office", "blocking": "Ravi sits at his desk; Sita stands.",
                "lines": [{"char": "ravi", "emotion": "laugh", "say": "[laughs] Sita, you came! [sighs] Finally."},
                          {"char": "sita", "emotion": "angry", "say": "Don't laugh at me."},
                          {"char": "narrator", "emotion": "serious", "say": "The boss walked in."}]}],
}


def test_tags_stripped_for_screen_kept_for_acting():
    assert el.strip_tags("[laughs] Hi [sighs] there") == "Hi there"
    assert el.acted_text("Don't laugh", "angry") == "[angry] Don't laugh"
    assert el.acted_text("[laughs] ok", "angry") == "[laughs] ok"  # already opens with a tag
    assert el.acted_text("ok", "calm") == "ok"

    b = S.bible_from_spec(SPEC, "en-IN", ["Comedy"])
    lesson = normalize_lesson(S.story_lesson(b, SCRIPT, 1, "en-IN", 1))
    sl = lesson["slides"][1]
    assert sl["blocking"].startswith("Ravi sits")
    first, second, narr = sl["items"][:3]
    assert first["say"] == "Sita, you came! Finally." and first["show"] == first["say"]
    assert first["tts"] == "[laughs] Sita, you came! [sighs] Finally."
    assert second["tts"] == "[angry] Don't laugh at me."
    assert "tts" not in narr
    units = S.story_units(lesson)
    assert units[1]["tts"].startswith("[laughs]") and units[1]["narration"] == "Sita, you came! Finally."

    lesson["slides"][1]["shots"] = {"ravi": "/files/videos/1/shots/a.jpg"}
    assert normalize_lesson(lesson)["slides"][1]["shots"] == {"ravi": "/files/videos/1/shots/a.jpg"}


VOICES = [
    {"id": "m1", "name": "Adam", "gender": "male", "age": "young", "accent": "american", "use": "conversational"},
    {"id": "m2", "name": "Bill", "gender": "male", "age": "old", "accent": "american", "use": "narration"},
    {"id": "m3", "name": "Clyde", "gender": "male", "age": "middle aged", "accent": "american", "use": "characters, deep"},
    {"id": "f1", "name": "Alice", "gender": "female", "age": "young", "accent": "british", "use": "conversational"},
    {"id": "f2", "name": "Bella", "gender": "female", "age": "young", "accent": "american", "use": "narration"},
    {"id": "x1", "name": "Narrator X", "gender": "male", "age": "middle aged", "accent": "", "use": "narrative_story"},
]


def test_elevenlabs_casting_and_unit_voice():
    b = S.bible_from_spec(SPEC, "en-IN", ["Comedy"])
    S.assign_elevenlabs_voices(b, VOICES)
    chars = {c["id"]: c for c in b["characters"]}
    females = {"sita", "chinni"}
    for cid, c in chars.items():
        assert c["voice"]["model"].startswith("elevenlabs:")
        g = next(v["gender"] for v in VOICES if v["id"] == c["voice"]["id"])
        assert (g == "female") == (cid in females), (cid, c["voice"])
    assert chars["ravi"]["voice"]["id"] != chars["bhairava"]["voice"]["id"]
    assert b["narrator_voice"]["model"].startswith("elevenlabs:")
    v = S.unit_voice(b, {"char": "ravi", "emotion": "shout"}, "en-IN")
    assert v["pace"] == 1.0 and v["id"] == chars["ravi"]["voice"]["id"]
    n = S.unit_voice(b, {"char": "narrator", "emotion": "serious"}, "en-IN")
    assert n["id"] == b["narrator_voice"]["id"]

    S.use_sarvam_voices(b, "en-IN")
    assert all(not c["voice"]["model"].startswith("elevenlabs") for c in b["characters"])
    assert "narrator_voice" not in b


def test_elevenlabs_synthesize_and_errors(monkeypatch):
    monkeypatch.setattr(settings, "ELEVENLABS_API_KEY", "k")
    monkeypatch.setattr(settings, "ELEVENLABS_MODEL", "eleven_v3")
    seen = {}

    def handler(req: httpx.Request):
        seen["url"], seen["key"] = str(req.url), req.headers.get("xi-api-key")
        seen["body"] = json.loads(req.content)
        return httpx.Response(200, content=b"\x01\x00" * 24000)  # 1 s of 24 kHz PCM

    wav = asyncio.run(el.synthesize("[angry] Get out!", "vid1", "te-IN", "elevenlabs:eleven_v3",
                                    _transport=httpx.MockTransport(handler)))
    assert "/v1/text-to-speech/vid1" in seen["url"] and "output_format=pcm_24000" in seen["url"]
    assert seen["key"] == "k"
    assert seen["body"] == {"text": "[angry] Get out!", "model_id": "eleven_v3", "language_code": "te"}
    with wave.open(io.BytesIO(wav)) as wf:
        assert wf.getframerate() == 24000 and abs(wf.getnframes() / 24000 - 1.0) < 1e-6

    def broke(req):
        return httpx.Response(402, json={"detail": {"type": "payment_required", "code": "insufficient_credits",
                                                    "message": "not enough credits"}})

    with pytest.raises(el.ElevenLabsError, match="credits"):
        asyncio.run(el.synthesize("hi", "v", "en-IN", None, _transport=httpx.MockTransport(broke)))


def test_elevenlabs_list_voices_pages(monkeypatch):
    monkeypatch.setattr(settings, "ELEVENLABS_API_KEY", "k")
    pages = iter([
        {"voices": [{"voice_id": "a", "name": "A", "labels": {"gender": "Male", "age": "young"}}],
         "has_more": True, "next_page_token": "t2"},
        {"voices": [{"voice_id": "b", "name": "B", "labels": {"Gender": "female"}}], "has_more": False},
    ])

    def handler(req):
        return httpx.Response(200, json=next(pages))

    out = asyncio.run(el.list_voices(_transport=httpx.MockTransport(handler)))
    assert [(v["id"], v["gender"]) for v in out] == [("a", "male"), ("b", "female")]


AVATAR_SCHEMA = {
    "components": {"schemas": {
        "Input": {"properties": {
            "image": {"type": "string", "format": "uri"},
            "audio": {"type": "string", "format": "uri"},
            "voice_script": {"type": "string"},
            "video_prompt": {"type": "string"},
            "resolution": {"allOf": [{"$ref": "#/components/schemas/resolution"}], "default": "1080p"},
        }},
        "resolution": {"type": "string", "enum": ["720p", "1080p"]},
    }},
}
SHOT_SCHEMA = {"components": {"schemas": {"Input": {"properties": {
    "prompt": {"type": "string"}, "input_image": {"type": "string", "format": "uri"},
    "aspect_ratio": {"allOf": [{"$ref": "#/components/schemas/aspect_ratio"}]},
    "output_format": {"allOf": [{"$ref": "#/components/schemas/output_format"}]}, "seed": {"type": "integer"},
}}, "aspect_ratio": {"enum": ["match_input_image", "1:1", "16:9"]}, "output_format": {"enum": ["jpg", "png"]}}}}


def test_replicate_schema_helpers():
    f = rc.input_fields(AVATAR_SCHEMA)
    assert f["resolution"]["enum"] == ["720p", "1080p"]
    assert rc.pick_field(f, "audio", uri=True) == "audio"
    assert rc.pick_field(f, "image", "portrait", uri=True, exclude=("audio",)) == "image"
    assert rc.pick_field(f, "video_prompt", "prompt") == "video_prompt"
    assert rc.pick_enum(f["resolution"], "720") == "720p"
    assert rc.first_url(["https://x/y.mp4"]) == "https://x/y.mp4"
    assert rc.first_url({"video": "https://x/z.mp4"}) == "https://x/z.mp4"


def _replicate_mock(schema, outputs):
    calls = []

    def handler(req: httpx.Request):
        calls.append((req.method, str(req.url), json.loads(req.content) if req.content else None))
        u = str(req.url)
        if req.method == "GET" and "/v1/models/" in u:
            return httpx.Response(200, json={"latest_version": {"id": "ver1", "openapi_schema": schema}})
        if req.method == "POST" and u.endswith("/predictions"):
            return httpx.Response(201, json={"id": "p1", "status": "processing",
                                             "urls": {"get": "https://api.replicate.com/v1/predictions/p1"}})
        if req.method == "GET" and u.endswith("/predictions/p1"):
            return httpx.Response(200, json={"id": "p1", "status": "succeeded", "output": outputs})
        if req.method == "GET" and u.startswith("https://replicate.delivery/"):
            assert req.headers["authorization"] == "Bearer tok"
            return httpx.Response(200, content=b"FILEDATA")
        return httpx.Response(404, json={"detail": "nope"})

    return calls, httpx.MockTransport(handler)


def test_replicate_talking_clip_and_shot(monkeypatch):
    monkeypatch.setattr(settings, "REPLICATE_API_TOKEN", "tok")
    monkeypatch.setattr(rc, "POLL_SECONDS", 0)
    rc._schema_cache.clear()

    calls, transport = _replicate_mock(AVATAR_SCHEMA, "https://replicate.delivery/out.mp4")
    monkeypatch.setattr(rc, "_TRANSPORT", transport)
    data = asyncio.run(rc.talking_clip("https://r2/shot.jpg", "https://r2/line.wav", "speaks angrily"))
    assert data == b"FILEDATA"
    post = next(c for c in calls if c[0] == "POST")
    assert "/models/prunaai/p-video-avatar/predictions" in post[1]
    assert post[2]["input"] == {"image": "https://r2/shot.jpg", "audio": "https://r2/line.wav",
                                "video_prompt": "speaks angrily", "resolution": "720p"}

    calls, transport = _replicate_mock(SHOT_SCHEMA, ["https://replicate.delivery/shot.jpg"])
    monkeypatch.setattr(rc, "_TRANSPORT", transport)
    assert asyncio.run(rc.character_shot("https://r2/face.png", "put him in an office", seed=7)) == b"FILEDATA"
    post = next(c for c in calls if c[0] == "POST")
    assert post[2]["input"] == {"prompt": "put him in an office", "input_image": "https://r2/face.png",
                                "aspect_ratio": "16:9", "seed": 7, "output_format": "jpg"}


def test_replicate_billing_error(monkeypatch):
    monkeypatch.setattr(settings, "REPLICATE_API_TOKEN", "tok")
    rc._schema_cache.clear()

    def handler(req):
        if "/v1/models/" in str(req.url) and req.method == "GET":
            return httpx.Response(200, json={"latest_version": {"id": "v", "openapi_schema": AVATAR_SCHEMA}})
        return httpx.Response(402, json={"detail": "You have insufficient credit"})

    monkeypatch.setattr(rc, "_TRANSPORT", httpx.MockTransport(handler))
    with pytest.raises(rc.ReplicateError, match="billing"):
        asyncio.run(rc.talking_clip("https://a", "https://b", "x"))


def test_shot_prompt_and_subtitle_only_overlay():
    b = S.bible_from_spec(SPEC, "te-IN", ["Comedy"])
    lesson = normalize_lesson(S.story_lesson(b, SCRIPT, 1, "te-IN", 1))
    ravi = S.find_char(b, "ravi")
    p = S.shot_prompt(b, ravi, lesson["slides"][1], "te-IN")
    assert "Ravi" in p and ravi["look"] in p and "Ravi sits at his desk" in p and "Telugu TV serial" in p
    assert "angrily" in S.talk_prompt(ravi, "angry")
    full = Image.open(io.BytesIO(S.story_overlay_png(b, lesson, 1, 1, {"ravi:happy": b""}, "te-IN")))
    sub = Image.open(io.BytesIO(S.story_overlay_png(b, lesson, 1, 1, {}, "te-IN", subtitle_only=True)))
    assert full.getpixel((290, 430))[3] == 255  # portrait card area drawn on the drama card
    assert sub.getpixel((290, 430))[3] == 0     # actors on screen: no portrait card
    assert sub.getpixel((960, 1000))[3] > 0     # but the subtitle is there


def test_episode_prompt_asks_for_acting_and_blocking():
    from app.services.claude_client import episode_system

    txt = episode_system("te-IN", 3, 300)
    assert "[laughs]" in txt and "blocking" in txt


def test_editor_accepts_elevenlabs_voice_and_keeps_id_case():
    assert el.tts_model_ok(None) and el.tts_model_ok("") and el.tts_model_ok("bulbul:v3")
    assert el.tts_model_ok("elevenlabs:eleven_v3") and el.tts_model_ok("elevenlabs:eleven_multilingual_v2")
    assert not el.tts_model_ok("elevenlabs:") and not el.tts_model_ok("elevenlabs:x y") and not el.tts_model_ok("gpt")
    assert el.clean_voice_id(" Shubh ", "bulbul:v3") == "shubh"
    assert el.clean_voice_id("21m00Tcm4TlvDq8ikWAM", "elevenlabs:eleven_v3") == "21m00Tcm4TlvDq8ikWAM"
    assert el.clean_voice_id("", "elevenlabs:eleven_v3") is None
    with pytest.raises(ValueError):
        el.clean_voice_id("bad/id", "elevenlabs:eleven_v3")

    # Per-scene save (PATCH /scenes/{id}) keeps the ElevenLabs id exactly.
    from types import SimpleNamespace

    from app.routers.scenes import patch_scene

    scene = SimpleNamespace(tts_model=None, voice_id=None)

    class DB:
        async def get(self, *_):
            return scene

        async def commit(self):
            pass

        async def refresh(self, _):
            pass

    out = asyncio.run(patch_scene(1, {"tts_model": "elevenlabs:eleven_v3", "voice_id": "AbC123xYz"}, DB()))
    assert (out.tts_model, out.voice_id) == ("elevenlabs:eleven_v3", "AbC123xYz")
    # Changing only the voice later still uses the scene's saved ElevenLabs model.
    asyncio.run(patch_scene(1, {"voice_id": "ZZtop9"}, DB()))
    assert scene.voice_id == "ZZtop9"


def test_editor_preview_plays_elevenlabs(monkeypatch):
    from app.routers import channels

    seen = {}

    async def fake(text, vid, language, model):
        seen.update(text=text, vid=vid, language=language, model=model)
        return b"WAV"

    monkeypatch.setattr(el, "synthesize", fake)
    out = asyncio.run(channels.voice_preview({"tts_model": "elevenlabs:eleven_v3", "voice_id": "AbC123",
                                              "language": "te-IN", "text": "Hello there"}))
    assert seen == {"text": "Hello there", "vid": "AbC123", "language": "te-IN", "model": "elevenlabs:eleven_v3"}
    assert out["content_type"] == "audio/wav"
