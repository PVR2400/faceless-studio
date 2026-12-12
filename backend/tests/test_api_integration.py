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

    async def fake_generate(topic, style_prompt, language="te-IN", target_words=1500):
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
