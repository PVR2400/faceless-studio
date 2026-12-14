"""Shot splitter: even-plan math, route validation, DB-backed split+assign."""
import asyncio
import json
import os
import shutil
import subprocess

import pytest

from app.workers.shot_job import plan_parts


def test_plan_parts_even_split():
    assert plan_parts(90, 3) == [(0.0, 30.0), (30.0, 30.0), (60.0, 30.0)]
    parts = plan_parts(100, 3)
    assert abs(sum(d for _, d in parts) - 100.0) < 0.01
    assert parts[-1][0] + parts[-1][1] == pytest.approx(100.0)
    assert plan_parts(10, 1) == [(0.0, 10.0)]


def test_from_url_validation():
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    r = client.post("/shots/from-url", json={"url": "https://example.com/video", "count": 3})
    assert r.status_code == 400
    r2 = client.post(
        "/shots/from-url",
        json={"url": "https://www.youtube.com/watch?v=abc", "count": 0},
    )
    assert r2.status_code == 400


@pytest.mark.skipif(
    os.environ.get("FS_RUN_DB_TESTS") != "1",
    reason="set FS_RUN_DB_TESTS=1 with a migrated test DB to run",
)
@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg required")
def test_split_upload_end_to_end_and_assign():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.storage import get_storage
    from app.workers.shot_job import _run_shot_job

    client = TestClient(app)
    ch = client.post(
        "/channels",
        json={
            "name": "Shots Channel",
            "language": "te-IN",
            "tts_provider": "sarvam",
            "voice_id": "priya",
            "tts_model": "bulbul:v3",
            "style_prompt": "Documentary",
        },
    )
    assert ch.status_code == 201, ch.text
    v = client.post(
        "/videos/manual",
        json={
            "channel_id": ch.json()["id"],
            "title": "Shots Assign Test",
            "script": " ".join(f"Sentence {i} of the narration here." for i in range(30)),
        },
    )
    assert v.status_code == 201, v.text
    video_id = v.json()["id"]

    # tiny 6s source video -> local storage as an upload would land
    src_path = "testdata/testsrc.mp4"
    os.makedirs("testdata", exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=orange:s=160x90:d=6:r=12",
         "-f", "lavfi", "-i", "sine=frequency=440:d=6", "-shortest", src_path],
        capture_output=True, check=True, timeout=120,
    )
    storage = get_storage()
    key = "shots/uploads/testsrc.mp4"
    with open(src_path, "rb") as fh:
        storage.put_file(key, fh, "video/mp4")  # returns URL; keep the key itself

    from app.db import AsyncSessionLocal
    from app.models import Job

    async def seed_job():
        async with AsyncSessionLocal() as s:
            job = Job(video_id=None, type="shots", status="queued")
            s.add(job)
            await s.commit()
            await s.refresh(job)
            return job.id

    job_id = asyncio.run(seed_job())
    arg = json.dumps({"kind": "upload", "key": key, "filename": "testsrc.mp4", "count": 3})
    asyncio.run(_run_shot_job(job_id, arg))

    r = client.get(f"/shots/{job_id}")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "done", body
    assert body["progress"] == 100
    manifest = body["manifest"]
    assert [p["label"] for p in manifest["parts"]] == ["Part-01", "Part-02", "Part-03"]
    for p in manifest["parts"]:
        assert storage.exists(p["key"])
        assert p["duration"] == pytest.approx(2.0, abs=0.6)
    assert manifest["zip_url"] and storage.exists(manifest["zip_url"].split("/files/", 1)[-1])

    a = client.post(f"/shots/{job_id}/assign", json={"video_id": video_id})
    assert a.status_code == 200, a.text
    assert a.json()["assigned"] == 3
    detail = client.get(f"/videos/{video_id}").json()
    filled = [s for s in detail["scenes"] if s["visual_url"]]
    assert len(filled) == 3
    assert filled[0]["visual_url"].endswith("part-01.mp4")
    assert filled[0]["visual_type"] == "video"


def test_yt_download_strategies_fallback_chain():
    from app.workers.shot_job import yt_download_strategies

    plain = yt_download_strategies()
    assert plain[0] == []  # default web client first
    assert any("player_client=ios" in " ".join(s) for s in plain)
    assert any("player_client=android" in " ".join(s) for s in plain)
    with_cookies = yt_download_strategies("/tmp/cookies.txt")
    assert all("--cookies" in s for s in with_cookies)
    assert all("/tmp/cookies.txt" in s for s in with_cookies)
