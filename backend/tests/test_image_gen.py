"""Image provider dispatch (auto fallback chain) + visual upload key uniqueness."""
import asyncio
import os
from types import SimpleNamespace

import pytest

import app.services.image_gen as ig


def _fake_settings(**over):
    base = dict(
        IMAGE_PROVIDER="auto",
        FAL_API_KEY="k",
        OPENAI_API_KEY="k",
        GEMINI_API_KEY="",
        FAL_IMAGE_MODEL="fal-ai/flux/dev",
        OPENAI_IMAGE_MODEL="gpt-image-1-mini",
        OPENAI_IMAGE_QUALITY="medium",
        GEMINI_IMAGE_MODEL="gemini-2.5-flash-image",
    )
    base.update(over)
    return SimpleNamespace(**base)


async def _boom(prompt):
    raise RuntimeError("User is locked. Reason: Exhausted balance")


def _ok(tag):
    async def _f(prompt):
        return (tag.encode(), ".png")

    return _f


def test_auto_falls_through_locked_fal_to_openai(monkeypatch):
    monkeypatch.setattr(ig, "settings", _fake_settings())
    monkeypatch.setattr(ig, "fal_generate_image", _boom)
    monkeypatch.setattr(ig, "openai_generate_image", lambda p: _ok("openai")(p))
    data, ext = asyncio.run(ig.generate_image_any("a scene"))
    assert (data, ext) == (b"openai", ".png")


def test_auto_falls_through_to_free_pollinations(monkeypatch):
    monkeypatch.setattr(ig, "settings", _fake_settings(OPENAI_API_KEY=""))
    monkeypatch.setattr(ig, "fal_generate_image", _boom)
    monkeypatch.setattr(ig, "pollinations_generate_image", lambda p: _ok("pollinations")(p))
    data, _ = asyncio.run(ig.generate_image_any("a scene"))
    assert data == b"pollinations"


def test_auto_skips_providers_without_keys(monkeypatch):
    monkeypatch.setattr(ig, "settings", _fake_settings(FAL_API_KEY="", OPENAI_API_KEY=""))
    called = []

    async def fal_spy(p):
        called.append("fal")
        return (b"fal", ".jpg")

    monkeypatch.setattr(ig, "fal_generate_image", fal_spy)
    monkeypatch.setattr(ig, "pollinations_generate_image", lambda p: _ok("free")(p))
    data, _ = asyncio.run(ig.generate_image_any("a scene"))
    assert data == b"free" and called == []


def test_auto_all_fail_raises_combined(monkeypatch):
    monkeypatch.setattr(ig, "settings", _fake_settings())
    monkeypatch.setattr(ig, "fal_generate_image", _boom)
    monkeypatch.setattr(ig, "openai_generate_image", _boom)
    monkeypatch.setattr(ig, "pollinations_generate_image", _boom)
    with pytest.raises(RuntimeError, match="All image providers failed"):
        asyncio.run(ig.generate_image_any("a scene"))


def test_explicit_provider_not_chained(monkeypatch):
    monkeypatch.setattr(ig, "settings", _fake_settings(IMAGE_PROVIDER="pollinations"))
    monkeypatch.setattr(ig, "pollinations_generate_image", lambda p: _ok("only")(p))
    data, _ = asyncio.run(ig.generate_image_any("a scene"))
    assert data == b"only"


def test_provider_label_auto(monkeypatch):
    monkeypatch.setattr(ig, "settings", _fake_settings())
    assert ig.provider_label() == "auto(fal>openai>gemini>pollinations)"


@pytest.mark.skipif(
    os.environ.get("FS_RUN_DB_TESTS") != "1",
    reason="set FS_RUN_DB_TESTS=1 with a migrated test DB to run",
)
def test_visual_upload_keys_are_unique_per_write():
    """Regression: deterministic keys made browsers show the cached old visual."""
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    ch = client.post(
        "/channels",
        json={
            "name": "Upload Key Channel",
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
            "title": "Key Test",
            "script": " ".join(f"Scene sentence number {i} happens here." for i in range(30)),
        },
    )
    assert v.status_code == 201, v.text
    detail = client.get(f"/videos/{v.json()['id']}").json()
    scene_id = detail["scenes"][0]["id"]

    payload = {"filename": "shot.jpg", "content_type": "image/jpeg"}
    k1 = client.post(f"/scenes/{scene_id}/visual-init", json=payload).json()["key"]
    k2 = client.post(f"/scenes/{scene_id}/visual-init", json=payload).json()["key"]
    assert k1 != k2
    assert k1.startswith(f"videos/{v.json()['id']}/visuals/001_")

    # Multipart replace: URL must change on every upload (no stale cache).
    png = b"\x89PNG\r\n\x1a\nfake"
    u1 = client.post(
        f"/scenes/{scene_id}/visual", files={"file": ("a.png", png, "image/png")}
    ).json()["visual_url"]
    u2 = client.post(
        f"/scenes/{scene_id}/visual", files={"file": ("b.png", png, "image/png")}
    ).json()["visual_url"]
    assert u1 and u2 and u1 != u2
