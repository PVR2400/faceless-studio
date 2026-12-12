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


def test_parse_vtt():
    from app.services.youtube_ref import parse_vtt

    vtt = (
        "WEBVTT\n\n"
        "00:00:00.500 --> 00:00:02.000\nHello <b>world</b>\n\n"
        "00:00:02.500 --> 00:00:04.000\nSecond line\ncontinued\n\n"
    )
    segs = parse_vtt(vtt)
    assert len(segs) == 2
    assert segs[0]["text"] == "Hello world" and segs[0]["start"] == 0.5
    assert "Second line continued" in segs[1]["text"]


def test_clone_analysis_degrades_without_transcript(monkeypatch):
    import app.services.clone_ref as clone_ref

    async def boom(url):
        raise RuntimeError("YouTube is blocking requests from this server")

    monkeypatch.setattr(clone_ref, "fetch_transcript_segments", boom)
    monkeypatch.setattr(clone_ref, "_extract_info_sync", lambda url: {
        "title": "Ref", "channel": "RefChan", "duration": 600,
        "language": "te", "thumbnail": "", "view_count": 10, "description": "bank crisis",
    })
    import asyncio

    result = asyncio.run(
        clone_ref.analyze_youtube_url("https://www.youtube.com/watch?v=GhANNjYIEBU")
    )
    assert result["transcript"] == ""
    assert result["warnings"] and "Transcript unavailable" in result["warnings"][0]
    assert result["suggestion"]["voice_id"] == "anand_hi_documentary"
    assert "None words" not in result["style_prompt_draft"]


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


def test_detect_language_by_script():
    from app.services.clone_ref import detect_language

    assert detect_language("అందరూ మునిగిపోతుంటే ఒక్క వీకెండ్", "", None) == "te-IN"
    assert detect_language("बैंक संकट explained", "", None) == "hi-IN"
    assert detect_language("Bank crisis explained", "", None) == "en-IN"
    assert detect_language("plain title", "", "te") == "te-IN"


def test_transcriptapi_fetcher(monkeypatch):
    import httpx

    from app.config import settings
    from app.services.youtube_ref import _fetch_via_transcript_api_sync

    monkeypatch.setattr(settings, "YOUTUBE_TRANSCRIPT_API_KEY", "test-key")

    def handler(request):
        assert request.headers.get("authorization") == "Bearer test-key"
        assert request.url.params.get("video_url") == "GhANNjYIEBU"
        assert request.url.params.get("format") == "json"
        return httpx.Response(
            200,
            json={
                "video_id": "GhANNjYIEBU",
                "language": "te",
                "transcript": [
                    {"text": "Hook one", "start": 0.5, "duration": 2.0},
                    {"text": "Hook two", "start": 2.5, "duration": 1.5},
                ],
                "length_seconds": 731,
            },
        )

    segs, lang = _fetch_via_transcript_api_sync(
        "GhANNjYIEBU", _transport=httpx.MockTransport(handler)
    )
    assert lang == "te"
    assert [s["text"] for s in segs] == ["Hook one", "Hook two"]
    assert segs[1]["start"] == 2.5


def test_parse_transcript_site_html():
    from app.services.youtube_ref import parse_transcript_site_html

    html = (
        "<html><body><nav>Menu</nav>"
        "<div><span>0:00</span><span>Hello <b>world</b></span></div>"
        "<div><span>0:05</span><span>Second line</span></div>"
        "<div><span>1:02</span><span>Third line</span></div>"
        "</body></html>"
    )
    segs = parse_transcript_site_html(html)
    assert [s["text"] for s in segs] == ["Hello world", "Second line", "Third line"]
    assert segs[0]["start"] == 0 and segs[2]["start"] == 62
    assert segs[0]["duration"] == 5


def test_clone_analysis_oembed_fallback(monkeypatch):
    import asyncio

    import app.services.clone_ref as clone_ref

    async def boom(url):
        raise RuntimeError("blocked")

    async def fake_oembed(video_id):
        return {"title": "How JPMorgan Won the 2008 Crisis", "channel": "Think Deep"}

    async def fake_vision(data, mime="image/jpeg"):
        return "warm cinematic grade"

    monkeypatch.setattr(clone_ref, "fetch_transcript_segments", boom)
    monkeypatch.setattr(clone_ref, "_extract_info_sync", lambda url: {})
    monkeypatch.setattr(clone_ref, "_fetch_oembed", fake_oembed)
    monkeypatch.setattr(clone_ref, "analyze_style_image", fake_vision)

    result = asyncio.run(
        clone_ref.analyze_youtube_url("https://www.youtube.com/watch?v=GhANNjYIEBU")
    )
    assert result["channel_name"] == "Think Deep"
    assert result["title"] == "How JPMorgan Won the 2008 Crisis"
    assert result["language"] == "en-IN"  # English title, no transcript hint
    assert result["suggestion"]["voice_id"] == "anand_hi_documentary"  # crisis keyword
    assert result["warnings"]
