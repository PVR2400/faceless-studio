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


def test_download_name_is_safe_ascii_with_extension():
    from types import SimpleNamespace

    from app.routers.files import _download_name

    req = lambda name=None: SimpleNamespace(query_params={"name": name} if name else {})  # noqa: E731
    assert _download_name(req("video-12.mp4"), "videos/12/final.mp4") == "video-12.mp4"
    assert _download_name(req("బావా ep 1"), "videos/12/final.mp4") == "ep-1.mp4"
    assert _download_name(req('x"; evil'), "videos/12/final.mp4") == "x-evil.mp4"
    assert _download_name(req(), "videos/12/final.mp4") == "final.mp4"


def test_every_x264_encode_is_bitrate_capped():
    """Talking clips encoded with uncapped ultrafast came out ~15 Mbps (406 MB / 3.7 min)."""
    import inspect

    from app.render import assemble as A

    src = inspect.getsource(A)
    assert A.VCAP[:2] == ["-maxrate", "5M"]
    assert src.count('"-preset", "ultrafast"') == src.count('"-preset", "ultrafast", *VCAP')
