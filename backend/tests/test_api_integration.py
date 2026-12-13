"""DB/API integration tests (opt-in: FS_RUN_DB_TESTS=1).

Requires a migrated Postgres + Redis reachable via DATABASE_URL/REDIS_URL:
    alembic upgrade head
    FS_RUN_DB_TESTS=1 pytest tests/test_api_integration.py
"""
import asyncio
import os

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.skipif(
    os.environ.get("FS_RUN_DB_TESTS") != "1",
    reason="set FS_RUN_DB_TESTS=1 with a migrated test DB to run",
)

from app.main import app  # noqa: E402
import app.workers.script_job as script_job_mod  # noqa: E402
from app.services.claude_client import SceneSpec, ScriptResult  # noqa: E402

client = TestClient(app)


def make_channel(**overrides):
    payload = {
        "name": "Integration Channel",
        "language": "te-IN",
        "tts_provider": "sarvam",
        "voice_id": "priya",
        "tts_model": "bulbul:v3",
        "tts_pace": 0.92,
        "style_prompt": "Documentary tone",
    }
    payload.update(overrides)
    r = client.post("/channels", json=payload)
    assert r.status_code == 201, r.text
    return r.json()


def test_channel_crud_and_patch():
    ch = make_channel()
    r = client.get("/channels")
    assert r.status_code == 200
    assert any(c["id"] == ch["id"] for c in r.json())

    r = client.patch(f"/channels/{ch['id']}", json={"name": "Renamed"})
    assert r.status_code == 200 and r.json()["name"] == "Renamed"

    # Invalid pace rejected
    r = client.patch(f"/channels/{ch['id']}", json={"tts_pace": 9.9})
    assert r.status_code == 400


def test_video_bulk_kind_and_delete():
    ch = make_channel()
    v = client.post(
        "/videos", json={"channel_id": ch["id"], "topic": "Bulk kind topic"}
    ).json()

    from app.db import AsyncSessionLocal
    from app.models import Scene

    async def add_scenes():
        async with AsyncSessionLocal() as s:
            s.add_all(
                [
                    Scene(video_id=v["id"], order=i, narration="n", visual_prompt="p")
                    for i in (1, 2)
                ]
            )
            await s.commit()

    asyncio.run(add_scenes())

    r = client.post(f"/videos/{v['id']}/scenes-kind", json={"visual_kind": "gif"})
    assert r.status_code == 200 and r.json()["updated"] == 2
    detail = client.get(f"/videos/{v['id']}").json()
    assert all(s["visual_kind"] == "gif" for s in detail["scenes"])

    r = client.delete(f"/videos/{v['id']}")
    assert r.status_code == 204
    assert client.get(f"/videos/{v['id']}").status_code == 404


def test_script_job_with_mocked_claude():
    ch = make_channel()

    async def fake_generate(topic, style_prompt, language="te-IN", target_words=1500,
                            style_transcript="", style_image_desc=""):
        assert language == "te-IN"
        return ScriptResult(
            title="Mock Title",
            description="Mock description",
            tags=["mock"],
            scenes=[
                SceneSpec(narration="First.", visual_prompt="launch pad", motion="zoom_in"),
                SceneSpec(narration="Second.", visual_prompt="orbit", motion="pan_left"),
            ],
        )

    orig = script_job_mod.generate_script
    script_job_mod.generate_script = fake_generate
    try:
        v = client.post(
            "/videos",
            json={"channel_id": ch["id"], "topic": "Mock script topic", "target_words": 300},
        ).json()
        detail = client.get(f"/videos/{v['id']}").json()
        job_id = detail["jobs"][0]["id"]
        script_job_mod.run_script_job(job_id)
    finally:
        script_job_mod.generate_script = orig

    detail = client.get(f"/videos/{v['id']}").json()
    assert detail["video"]["status"] == "scripted"
    assert detail["video"]["title"] == "Mock Title"
    assert len(detail["scenes"]) == 2
    assert detail["jobs"][0]["status"] == "done"


def test_multi_speaker_voice_resolution():
    import io
    import wave as wav_mod

    import app.workers.voice_job as voice_job_mod

    def make_wav():
        buf = io.BytesIO()
        with wav_mod.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(22050)
            w.writeframes(b"\x00\x00" * 2205)
        return buf.getvalue()

    calls = []

    async def fake_synth(text, api_key="", language="te-IN", voice_id=None,
                         model=None, pace=1.0, temperature=None, _transport=None):
        calls.append({"voice": voice_id, "model": model, "pace": pace})
        return make_wav()

    ch = make_channel(voice_id="shubh", tts_model="bulbul:v3", tts_pace=1.0)
    v = client.post(
        "/videos", json={"channel_id": ch["id"], "topic": "Multi speaker topic"}
    ).json()

    from app.db import AsyncSessionLocal
    from app.models import Scene

    async def add_scenes():
        async with AsyncSessionLocal() as s:
            s.add_all(
                [
                    Scene(video_id=v["id"], order=i, narration=f"line {i}", visual_prompt="p")
                    for i in (1, 2)
                ]
            )
            await s.commit()

    asyncio.run(add_scenes())
    detail = client.get(f"/videos/{v['id']}").json()
    s2 = detail["scenes"][1]

    r = client.post(
        f"/videos/{v['id']}/scenes-voice",
        json={"voice_id": "kavitha_te_narration", "tts_model": "bulbul:v4-flash", "tts_pace": 1.05},
    )
    assert r.status_code == 200 and r.json()["updated"] == 2
    r = client.patch(f"/scenes/{s2['id']}", json={"voice_id": "tarun", "tts_model": "bulbul:v3"})
    assert r.status_code == 200 and r.json()["voice_id"] == "tarun"

    orig = voice_job_mod.synthesize
    voice_job_mod.synthesize = fake_synth
    try:
        r = client.post(f"/videos/{v['id']}/voice")
        assert r.status_code == 202
        voice_job_mod.run_voice_job(r.json()["job_id"])
    finally:
        voice_job_mod.synthesize = orig

    assert calls[0] == {"voice": "kavitha_te_narration", "model": "bulbul:v4-flash", "pace": 1.05}
    assert calls[1]["voice"] == "tarun" and calls[1]["model"] == "bulbul:v3"


def test_script_job_inserts_channel_cta_scenes():
    import app.workers.script_job as script_job_mod2
    from app.services.claude_client import SceneSpec as _SS, ScriptResult as _SR

    ch = make_channel(
        intro_text="INTRO LINE",
        subscribe_mid_text="MID SUBSCRIBE",
        subscribe_end_text="END SUBSCRIBE",
    )
    assert ch["intro_text"] == "INTRO LINE"

    async def fake_generate2(topic, style_prompt, language="te-IN", target_words=1500,
                             style_transcript="", style_image_desc=""):
        return _SR(
            title="T",
            description="D",
            tags=[],
            scenes=[_SS(narration=f"S{i}", visual_prompt=f"p{i}") for i in range(1, 5)],
        )

    orig = script_job_mod2.generate_script
    script_job_mod2.generate_script = fake_generate2
    try:
        v = client.post(
            "/videos", json={"channel_id": ch["id"], "topic": "CTA topic", "target_words": 300}
        ).json()
        job_id = client.get(f"/videos/{v['id']}").json()["jobs"][0]["id"]
        script_job_mod2.run_script_job(job_id)
    finally:
        script_job_mod2.generate_script = orig

    detail = client.get(f"/videos/{v['id']}").json()
    narrations = [s["narration"] for s in detail["scenes"]]
    assert narrations[0] == "INTRO LINE", narrations
    assert narrations[-1] == "END SUBSCRIBE", narrations
    assert "MID SUBSCRIBE" in narrations
    mid_idx = narrations.index("MID SUBSCRIBE")
    assert 0 < mid_idx < len(narrations) - 1
    assert len(narrations) == 7  # 4 generated + intro + mid + end
    assert detail["video"]["script"].startswith("INTRO LINE")
