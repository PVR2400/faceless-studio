"""Overlay (ad/promo) + scene add/remove tests."""
import os

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.render.assemble import OVERLAY_POSITIONS, build_ticker_filter

client = TestClient(app)


def test_ticker_filter_and_positions():
    s = build_ticker_filter("Subscribe now: daily videos")
    assert "mod(t*150" in s and "box=1" in s and "fontsize=34" in s
    assert OVERLAY_POSITIONS["bottom-right"] == "W-w-24:H-h-24"
    assert OVERLAY_POSITIONS["top-left"] == "24:24"


@pytest.mark.skipif(
    os.environ.get("FS_RUN_DB_TESTS") != "1",
    reason="set FS_RUN_DB_TESTS=1 with a migrated test DB to run",
)
def test_add_remove_scene_renumbers():
    ch = client.post(
        "/channels",
        json={"name": "SceneCh", "language": "te-IN", "tts_provider": "sarvam", "style_prompt": ""},
    ).json()
    v = client.post("/videos", json={"channel_id": ch["id"], "topic": "Scene ops"}).json()

    import asyncio

    from app.db import AsyncSessionLocal
    from app.models import Scene

    async def add2():
        async with AsyncSessionLocal() as s:
            s.add_all([
                Scene(video_id=v["id"], order=1, narration="one", visual_prompt="p1"),
                Scene(video_id=v["id"], order=2, narration="two", visual_prompt="p2"),
            ])
            await s.commit()

    asyncio.run(add2())
    detail = client.get(f"/videos/{v['id']}").json()
    first = detail["scenes"][0]

    r = client.post(f"/videos/{v['id']}/scenes", json={"after_scene_id": first["id"]})
    assert r.status_code == 201, r.text
    assert r.json()["order"] == 2
    detail = client.get(f"/videos/{v['id']}").json()
    assert [s["order"] for s in detail["scenes"]] == [1, 2, 3]
    assert detail["scenes"][1]["id"] == r.json()["id"]

    r = client.delete(f"/scenes/{r.json()['id']}")
    assert r.status_code == 204
    detail = client.get(f"/videos/{v['id']}").json()
    assert [s["order"] for s in detail["scenes"]] == [1, 2]
    assert [s["narration"] for s in detail["scenes"]] == ["one", "two"]


@pytest.mark.skipif(
    os.environ.get("FS_RUN_DB_TESTS") != "1",
    reason="set FS_RUN_DB_TESTS=1 with a migrated test DB to run",
)
def test_render_job_resolves_channel_overlay(monkeypatch):
    import asyncio
    import io
    import wave as wav_mod
    from pathlib import Path

    import app.workers.render_job as rj
    from app.db import AsyncSessionLocal
    from app.models import Scene
    from app.storage import get_storage

    def make_wav():
        buf = io.BytesIO()
        with wav_mod.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(22050)
            w.writeframes(b"\x00\x00" * 2205)
        return buf.getvalue()

    ch = client.post(
        "/channels",
        json={"name": "OverlayCh", "language": "te-IN", "tts_provider": "sarvam", "style_prompt": ""},
    ).json()
    r = client.patch(
        f"/channels/{ch['id']}",
        json={"overlay_type": "scroll", "overlay_text": "Promo text"},
    )
    assert r.status_code == 200, r.text

    v = client.post("/videos", json={"channel_id": ch["id"], "topic": "Overlay render"}).json()
    storage = get_storage()

    async def setup():
        async with AsyncSessionLocal() as s:
            storage.put_bytes(f"videos/{v['id']}/audio/001.wav", make_wav(), "audio/wav")
            storage.put_bytes(f"videos/{v['id']}/visuals/001.jpg", b"IMG", "image/jpeg")
            s.add(
                Scene(
                    video_id=v["id"],
                    order=1,
                    narration="n",
                    visual_prompt="p",
                    audio_url=f"/files/videos/{v['id']}/audio/001.wav",
                    visual_url=f"/files/videos/{v['id']}/visuals/001.jpg",
                )
            )
            await s.commit()

    asyncio.run(setup())
    seen = {}

    def fake_assemble(project_dir, **kw):
        seen.update(kw)
        out = Path(project_dir) / "out"
        out.mkdir(parents=True, exist_ok=True)
        (out / "final.mp4").write_bytes(b"FINAL" * 50)
        return {"final": str(out / "final.mp4")}

    monkeypatch.setattr(rj, "assemble_project", fake_assemble)
    r = client.post(f"/videos/{v['id']}/render")
    assert r.status_code == 202, r.text
    rj.run_render_job(r.json()["job_id"])
    assert seen.get("overlay_type") == "scroll", seen
    assert seen.get("overlay_text") == "Promo text", seen
