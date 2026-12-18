"""API key protection: only the web app's /backend proxy may call the API."""
import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(settings, "API_SECRET", "s3cret-key-for-tests")
    return TestClient(app)


def test_routes_need_the_api_key(client):
    assert client.get("/videos").status_code == 401
    assert client.get("/docs").status_code == 401
    assert client.get("/openapi.json").status_code == 401
    assert client.get("/files/videos/1/final.mp4").status_code == 401
    assert client.get("/videos", headers={"x-api-key": "wrong"}).status_code == 401
    assert client.delete("/videos/1", headers={"x-api-key": ""}).status_code == 401


def test_open_paths_and_correct_key(client):
    assert client.get("/health").status_code == 200
    # Google's redirect lands here without a key; a forged state is refused.
    r = client.get("/publish/youtube/callback?state=1:9999999999:n:bad&code=x", follow_redirects=False)
    assert r.status_code in (302, 307) and "invalid" in r.headers["location"]
    r = client.get("/openapi.json", headers={"x-api-key": "s3cret-key-for-tests"})
    assert r.status_code == 200


def test_without_secret_the_api_stays_open_for_local_dev(monkeypatch):
    monkeypatch.setattr(settings, "API_SECRET", "")
    assert TestClient(app).get("/openapi.json").status_code == 200
