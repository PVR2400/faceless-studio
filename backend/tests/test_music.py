"""Music library + generation tests (mocked network, generator local)."""
import asyncio
import io
import wave

import httpx
import pytest


def test_generate_track_valid_wav():
    from app.services.music_gen import generate_track

    data = generate_track("calm documentary", seconds=10)
    assert data[:4] == b"RIFF"
    with wave.open(io.BytesIO(data), "rb") as w:
        assert w.getframerate() == 22050
        assert abs(w.getnframes() / w.getframerate() - 10) < 0.5
        frames = w.readframes(w.getnframes())
    import struct

    samples = struct.unpack(f"<{len(frames) // 2}h", frames)
    peak = max(abs(s) for s in samples) / 32768
    assert 0.3 < peak <= 1.0  # normalized, not silent/clipping
    # Audibility: zero-crossing rate must reflect real pitched content
    # (regression: a phase-math bug once produced subsonic ~0.01Hz output)
    zc = sum(1 for a, b in zip(samples, samples[1:]) if (a < 0) != (b < 0))
    zcr = zc / max(len(samples), 1)  # per sample; ~0.01+ for 200Hz content @22050Hz
    assert zcr > 0.005, zcr
    rms = (sum((s / 32768) ** 2 for s in samples[::37]) / max(len(samples[::37]), 1)) ** 0.5
    assert rms > 0.03, rms


def test_generate_track_moods_and_fallback():
    from app.services.music_gen import generate_track

    for mood in ("tense thriller drone", "uplifting hopeful", "sad melancholy", "unknown-xyz"):
        data = generate_track(mood, seconds=10)
        assert data[:4] == b"RIFF" and len(data) > 10000


def test_search_music_parses_openverse():
    from app.services.stock import search_music

    def handler(request):
        assert "api.openverse.org/v1/audio" in str(request.url)
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "title": "Calm Piano",
                        "creator": "Jane Composer",
                        "duration": 184,
                        "url": "https://freesound.org/previews/1/calm.mp3",
                        "license": "cc0",
                        "foreign_landing_url": "https://freesound.org/people/jane/",
                    },
                    {"title": "No URL", "url": ""},
                ]
            },
        )

    tracks = asyncio.run(
        search_music("calm piano", _transport=httpx.MockTransport(handler))
    )
    assert len(tracks) == 1
    assert tracks[0]["title"] == "Calm Piano"
    assert tracks[0]["creator"] == "Jane Composer"
    assert tracks[0]["duration"] == 184
    assert tracks[0]["url"].endswith("calm.mp3")


def test_fetch_music_by_url_allowlist():
    from app.services.stock import fetch_music_bytes_by_url

    # non-allowlisted host rejected
    async def run_evil():
        await fetch_music_bytes_by_url("https://evil.example.com/track.mp3")

    with pytest.raises(ValueError):
        asyncio.run(run_evil())

    # plain http rejected
    async def run_http():
        await fetch_music_bytes_by_url("http://freesound.org/previews/1/x.mp3")

    with pytest.raises(ValueError):
        asyncio.run(run_http())

    def handler(request):
        return httpx.Response(200, content=b"FAKEMP3DATA", headers={"Content-Type": "audio/mpeg"})

    data, ext = asyncio.run(
        fetch_music_bytes_by_url(
            "https://freesound.org/previews/1/calm.mp3",
            _transport=httpx.MockTransport(handler),
        )
    )
    assert data == b"FAKEMP3DATA" and ext == ".mp3"


def test_music_picker_endpoints_mocked(monkeypatch):
    """Generate-music + fetch-by-url wiring on channels router (DB-free mocks)."""
    from fastapi.testclient import TestClient

    import app.routers.channels as ch_router
    from app.main import app

    async def fake_by_url(url, _transport=None):
        return b"FAKETRACK", ".mp3"

    monkeypatch.setattr(ch_router, "fetch_music_bytes_by_url", fake_by_url)
    client = TestClient(app)
    # search endpoint shape (network mocked at stock layer is complex; just assert route exists)
    r = client.get("/openapi.json")
    assert "/music/search" in r.json()["paths"]
    assert "/channels/{channel_id}/generate-music" in r.json()["paths"]
