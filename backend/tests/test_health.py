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
