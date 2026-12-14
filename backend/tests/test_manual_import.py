"""Manual script import: local parser (always runs) + DB/API (opt-in)."""
import os

import pytest

from app.services.script_import import parse_script_import


def test_scene_format_preserves_pairs_and_ignores_heading_title():
    text = """Here is the script you asked for:
Scene 1: The Hook
Narration: In September 2008 Lehman Brothers fell in a single weekend.
Visual prompt: Lehman headquarters at dawn, dark cinematic wide shot
Scene 2
Narration: The bank began in 1850 as a small cotton brokerage in Alabama.
Visual prompt: 1850s cotton trading office, sepia tones"""
    scenes = parse_script_import(text)
    assert len(scenes) == 2
    assert scenes[0]["narration"].startswith("In September 2008")
    assert "The Hook" not in scenes[0]["narration"]
    assert scenes[0]["visual_prompt"].startswith("Lehman headquarters")
    assert scenes[1]["visual_prompt"].startswith("1850s cotton")


def test_scene_format_one_line():
    text = "Scene 1 — Narration: Markets fell hard today. Visual prompt: stock chart red candles"
    scenes = parse_script_import(text)
    assert len(scenes) == 1
    assert scenes[0]["narration"] == "Markets fell hard today."
    assert scenes[0]["visual_prompt"] == "stock chart red candles"


def test_plain_script_grouped_by_words():
    sent = " ".join(f"Sentence number {i} has five words." for i in range(20))  # 6 words each, 120 total
    scenes = parse_script_import(sent, words_per_scene=40)
    assert len(scenes) == 3  # 42-word groups (7 sentences) x2 + remainder
    assert all(s["visual_prompt"] for s in scenes)
    assert sum(len(s["narration"].split()) for s in scenes) == 120


def test_plain_paragraph_break_flushes_scene():
    text = "Short first paragraph here.\n\nSecond paragraph also quite short."
    scenes = parse_script_import(text, words_per_scene=40)
    assert len(scenes) == 2


def test_long_sentence_hard_split():
    text = " ".join(f"word{i}" for i in range(100)) + "."
    scenes = parse_script_import(text, words_per_scene=40)
    assert [len(s["narration"].split()) for s in scenes] == [40, 40, 20]


def test_telugu_sentences_split_on_danda_and_punctuation():
    text = "మొదటి వాక్యం ఇది. రెండవ వాక్యం కూడా ఉంది! మూడవ వాక్యం? నాల్గవ వాక్యం చివరిది."
    scenes = parse_script_import(text, words_per_scene=15)
    assert len(scenes) == 1
    assert scenes[0]["narration"].count(".") + scenes[0]["narration"].count("!") >= 3


def test_empty_and_tiny_inputs():
    assert parse_script_import("") == []
    assert parse_script_import("   \n\n  ") == []


@pytest.mark.skipif(
    os.environ.get("FS_RUN_DB_TESTS") != "1",
    reason="set FS_RUN_DB_TESTS=1 with a migrated test DB to run",
)
def test_manual_video_create_via_api():
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    ch = client.post(
        "/channels",
        json={
            "name": "Manual Channel",
            "language": "te-IN",
            "tts_provider": "sarvam",
            "voice_id": "priya",
            "tts_model": "bulbul:v3",
            "style_prompt": "Documentary",
        },
    )
    assert ch.status_code == 201, ch.text
    ch_id = ch.json()["id"]

    script = (
        "Scene 1\n"
        "Narration: In 2008 the world financial system nearly collapsed overnight.\n"
        "Visual prompt: wall street panic cinematic\n"
        "Scene 2\n"
        "Narration: Lehman had survived every crisis for 158 years before this week.\n"
        "Visual prompt: old bank building archival photo"
    )
    r = client.post(
        "/videos/manual",
        json={
            "channel_id": ch_id,
            "title": "The Lehman Collapse",
            "description": "How Lehman fell.",
            "tags": ["history", "finance"],
            "script": script,
        },
    )
    assert r.status_code == 201, r.text
    v = r.json()
    assert v["status"] == "scripted"
    assert v["title"] == "The Lehman Collapse"
    assert v["tags"] == ["history", "finance"]

    detail = client.get(f"/videos/{v['id']}").json()
    assert len(detail["scenes"]) == 2
    assert detail["scenes"][0]["visual_prompt"].startswith("wall street")
    assert detail["jobs"] == []  # no script job queued — manual path uses no API

    # Plain script also works via API
    plain = " ".join(f"This is sentence {i} of the narration." for i in range(30))
    r2 = client.post(
        "/videos/manual",
        json={"channel_id": ch_id, "title": "Plain One", "script": plain, "words_per_scene": 40},
    )
    assert r2.status_code == 201, r2.text
    detail2 = client.get(f"/videos/{r2.json()['id']}").json()
    assert len(detail2["scenes"]) >= 2

    # Validation
    bad = client.post(
        "/videos/manual",
        json={"channel_id": ch_id, "title": "T", "script": "too short"},
    )
    assert bad.status_code == 400
    missing = client.post(
        "/videos/manual",
        json={"channel_id": 999999, "title": "T", "script": plain},
    )
    assert missing.status_code == 404


def test_insert_channel_cta_positions():
    from app.services.script_import import insert_channel_cta

    body = [{"narration": f"body {i}", "visual_prompt": "p", "image_keywords": "k"} for i in range(4)]
    out = insert_channel_cta(body, "INTRO LINE", "MID LINE", "END LINE")
    assert out[0]["narration"] == "INTRO LINE"
    assert out[-1]["narration"] == "END LINE"
    assert out[2]["narration"] == "MID LINE"  # inserted at middle of post-intro list
    assert len(out) == 7
    # No CTA configured -> unchanged
    assert insert_channel_cta(body, None, "", None) == body


@pytest.mark.skipif(
    os.environ.get("FS_RUN_DB_TESTS") != "1",
    reason="set FS_RUN_DB_TESTS=1 with a migrated test DB to run",
)
def test_manual_video_includes_channel_cta_by_default():
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    ch = client.post(
        "/channels",
        json={
            "name": "CTA Channel",
            "language": "te-IN",
            "tts_provider": "sarvam",
            "voice_id": "priya",
            "tts_model": "bulbul:v3",
            "style_prompt": "Documentary",
        },
    )
    assert ch.status_code == 201, ch.text
    ch_id = ch.json()["id"]
    r = client.patch(
        f"/channels/{ch_id}",
        json={
            "intro_text": "నమస్కారం, మీరు చూస్తున్నారు CTA Channel.",
            "subscribe_mid_text": "ఇలాంటి కథలు నచ్చితే Subscribe చేయండి.",
            "subscribe_end_text": "మళ్ళీ కలుద్దాం తదుపరి వీడియోలో.",
        },
    )
    assert r.status_code == 200, r.text

    plain = " ".join(f"This is sentence {i} of the body narration." for i in range(30))
    v = client.post(
        "/videos/manual",
        json={"channel_id": ch_id, "title": "CTA Test", "script": plain, "words_per_scene": 40},
    )
    assert v.status_code == 201, v.text
    detail = client.get(f"/videos/{v.json()['id']}").json()
    narrations = [s["narration"] for s in detail["scenes"]]
    assert narrations[0].startswith("నమస్కారం")
    assert narrations[-1].startswith("మళ్ళీ కలుద్దాం")
    assert any(n.startswith("ఇలాంటి కథలు") for n in narrations)
    # body scenes are all present between intro and end
    assert len(narrations) >= 5


@pytest.mark.skipif(
    os.environ.get("FS_RUN_DB_TESTS") != "1",
    reason="set FS_RUN_DB_TESTS=1 with a migrated test DB to run",
)
def test_stop_render_job_resets_video_status():
    """Regression: cancelling a running render left video.status='rendering'
    forever (UI stuck on 'Generating')."""
    import asyncio as _asyncio

    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    ch = client.post(
        "/channels",
        json={
            "name": "Stop Channel",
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
            "title": "Stop Test",
            "script": " ".join(f"Sentence {i} of the narration here." for i in range(30)),
        },
    )
    assert v.status_code == 201, v.text
    vid = v.json()["id"]

    from app.db import AsyncSessionLocal
    from app.models import Job, Video

    async def seed_running_render():
        async with AsyncSessionLocal() as s:
            video = await s.get(Video, vid)
            video.status = "rendering"
            job = Job(video_id=vid, type="render", status="running", attempts=1)
            s.add(job)
            await s.commit()
            await s.refresh(job)
            return job.id

    job_id = _asyncio.run(seed_running_render())
    r = client.post(f"/jobs/{job_id}/stop")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "cancelled"
    detail = client.get(f"/videos/{vid}").json()
    assert detail["video"]["status"] == "visuals_ready"


@pytest.mark.skipif(
    os.environ.get("FS_RUN_DB_TESTS") != "1",
    reason="set FS_RUN_DB_TESTS=1 with a migrated test DB to run",
)
def test_job_progress_field_roundtrip():
    import asyncio as _asyncio

    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    ch = client.post(
        "/channels",
        json={
            "name": "Progress Channel",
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
            "title": "Progress Test",
            "script": " ".join(f"Sentence {i} of the narration here." for i in range(30)),
        },
    )
    assert v.status_code == 201, v.text
    from app.db import AsyncSessionLocal
    from app.models import Job

    async def seed():
        async with AsyncSessionLocal() as s:
            job = Job(video_id=v.json()["id"], type="render", status="running", attempts=1, progress=42)
            s.add(job)
            await s.commit()
            await s.refresh(job)
            return job.id

    job_id = _asyncio.run(seed())
    r = client.get(f"/jobs/{job_id}")
    assert r.status_code == 200, r.text
    assert r.json()["progress"] == 42
