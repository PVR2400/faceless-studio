"""Health + app wiring tests (no DB connection required)."""
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_ok():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_openapi_includes_core_routes():
    paths = client.get("/openapi.json").json()["paths"]
    for expected in (
        "/health",
        "/channels",
        "/videos",
        "/videos/{video_id}/render",
        "/videos/{video_id}/scenes-kind",
        "/channels/voice-preview",
        "/jobs/{job_id}/stop",
        "/files/{path}",
    ):
        assert expected in paths, expected


def test_parse_range_header():
    from app.routers.files import _parse_range

    import pytest as _pytest

    assert _parse_range(None, 1000) == (0, 999)
    assert _parse_range("bytes=0-99", 1000) == (0, 99)
    assert _parse_range("bytes=500-", 1000) == (500, 999)
    assert _parse_range("bytes=-100", 1000) == (900, 999)
    assert _parse_range("bytes=990-5000", 1000) == (990, 999)
    for bad in ("bytes=1000-", "items=0-9", "bytes=-0", "bytes=abc"):
        with _pytest.raises(ValueError):
            _parse_range(bad, 1000)
