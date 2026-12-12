"""YouTube clone-analysis tests (unit + mocked endpoint; DB part opt-in)."""
import os

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.clone_ref import compute_stats, suggest_voice
from app.services.youtube_ref import extract_video_id

client = TestClient(app)


def test_extract_video_id_variants():
    assert extract_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert extract_video_id("https://youtu.be/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert extract_video_id("https://youtube.com/shorts/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert extract_video_id("not a url") is None


def test_compute_stats():
    segs = [
        {"text": " ".join(["word"] * 10), "start": float(i * 10), "duration": 9.0}
        for i in range(12)
    ]
    st = compute_stats(segs, 120)
    assert st["word_count"] == 120
    assert st["wpm"] == 61


def test_suggest_voice_buckets():
    newsy = suggest_voice("Bank crisis explained", "", "te-IN", 95)
    assert newsy["voice_id"] == "anand_hi_documentary"
    assert newsy["tts_pace"] == 0.92
    story = suggest_voice("A calm story", "", "te-IN", 160)
    assert story["voice_id"] == "tarun_te_narration"
    assert story["tts_pace"] == 1.08


def test_clone_analyze_endpoint_mocked(monkeypatch):
    import app.routers.channels as ch_router

    async def fake_analyze(url):
        return {
            "video_id": "x",
            "title": "Ref",
            "channel_name": "RefChan",
            "duration_seconds": 600,
            "view_count": 100,
            "language": "te-IN",
            "thumbnail_base64": "",
            "thumbnail_mime": "image/jpeg",
            "thumbnail_url": "",
            "style_image_desc": "warm grade",
            "transcript": "hook text",
            "stats": {"word_count": 100, "wpm": 120, "median_sentence_words": 7,
                      "question_count": 1, "hook_text": "hook"},
            "suggestion": {"tts_model": "bulbul:v4-flash", "voice_id": "anand_hi_documentary",
                           "tts_pace": 1.0, "detected_style": "documentary"},
            "style_prompt_draft": "match ref",
        }

    monkeypatch.setattr(ch_router, "analyze_youtube_url", fake_analyze)
    r = client.post("/channels/clone-analyze", json={"url": "https://youtu.be/abc123XYZ"})
    assert r.status_code == 200
    assert r.json()["suggestion"]["voice_id"] == "anand_hi_documentary"
    assert client.post("/channels/clone-analyze", json={"url": ""}).status_code == 400


@pytest.mark.skipif(
    os.environ.get("FS_RUN_DB_TESTS") != "1",
    reason="set FS_RUN_DB_TESTS=1 with a migrated test DB to run",
)
def test_cloned_channel_persists_style_fields():
    r = client.post(
        "/channels",
        json={
            "name": "Clone Persistence",
            "language": "te-IN",
            "tts_provider": "sarvam",
            "voice_id": "anand_hi_documentary",
            "tts_model": "bulbul:v4-flash",
            "tts_pace": 1.0,
            "style_prompt": "Match reference",
            "style_transcript": "Hook text here.",
            "style_image_desc": "Warm amber cinematic grade",
            "watermark_text": "@Clone",
            "watermark_type": "motion",
        },
    )
    assert r.status_code == 201, r.text
    ch = r.json()
    assert ch["style_transcript"] == "Hook text here."
    assert ch["watermark_type"] == "motion"
