"""SEO metadata, thumbnail composition, watermark-strip tests."""
import os

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.render.assemble import _strip_segment, motion_filter
from app.services.thumbnail import wrap_title

client = TestClient(app)


def test_wrap_title():
    lines = wrap_title("How JPMorgan Won The 2008 Crisis Forever")
    assert 1 < len(lines) <= 3
    assert all(len(l) <= 20 for l in lines)
    assert wrap_title("") == []
    assert not lines[-1].endswith("…")  # fits in 3 lines -> no ellipsis
    long = wrap_title("one two three four five six seven eight nine ten eleven twelve", per_line=8)
    assert len(long) == 3 and long[-1].endswith("…")


def test_thumbnail_title_ass_uses_script_font_and_escapes():
    from app.services.thumbnail import build_title_ass, font_for_text

    assert font_for_text("బ్లాక్ టైగర్") == "Noto Sans Telugu"
    assert font_for_text("भारत") == "Noto Sans Devanagari"
    assert font_for_text("Black Tiger") == "Noto Sans"
    ass = build_title_ass(["బ్లాక్ {x}", "line\\2"], "Noto Sans Telugu")
    assert "Style: Title,Noto Sans Telugu," in ass
    assert "బ్లాక్ (x)\\Nline/2" in ass


def test_strip_segment_and_motion_filter():
    assert _strip_segment(0) == ""
    assert "crop=iw:ih*0.880" in _strip_segment(0.12)
    # Ken Burns: the bottom strip is cropped ONCE on the source frame, before
    # zoompan (which rescales back to 1920x1080) — 12% of 1080 -> keep 950 rows.
    mf = motion_filter("zoom_in", 90, 0.12)
    pre, _, post = mf.partition("zoompan")
    assert "crop=1920:950:0:0" in pre
    assert "s=1920x1080" in post and "crop=" not in post
    # no strip requested -> only the aspect-fill crop, no bottom crop
    plain = motion_filter("zoom_in", 90, 0.0)
    assert "crop=1920:950" not in plain
    assert plain.partition("zoompan")[0].count("crop=") == 1


class _FakeSession:
    """Stand-in for the DB session: db.get(Model, id) looks up a dict."""

    def __init__(self, rows):
        self.rows = rows

    async def get(self, model, ident):
        return self.rows.get((model.__name__, ident))


def _override_db(rows):
    from app.db import get_db

    async def fake_get_db():
        yield _FakeSession(rows)

    app.dependency_overrides[get_db] = fake_get_db


def test_generate_metadata_mocked(monkeypatch):
    """Runs without Postgres: the DB dependency is replaced by a fake session."""
    from types import SimpleNamespace

    import app.routers.videos as videos_router
    from app.db import get_db
    from app.services.claude_client import SeoResult

    seen = {}

    async def fake_seo(topic, script, language="te-IN", channel_name=""):
        seen.update(topic=topic, language=language, channel_name=channel_name)
        if "boom" in topic:
            raise RuntimeError("Claude unavailable")
        return SeoResult(
            titles=["158-Year-Old Bank Died Overnight! | Lehman Story"],
            description="Hook line.\n\nBody text.\n\n#finance #telugu",
            tags=["lehman", "2008 crisis"],
        )

    monkeypatch.setattr(videos_router, "generate_seo_metadata", fake_seo)
    channel = SimpleNamespace(language="te-IN", name="Telugu Docs")
    rows = {
        ("Video", 1): SimpleNamespace(topic="Lehman Brothers collapse", script="s", channel_id=7),
        ("Video", 2): SimpleNamespace(topic="boom", script="", channel_id=7),
        ("Channel", 7): channel,
    }
    _override_db(rows)
    try:
        # missing video -> 404, not a 500
        assert client.post("/videos/999999/generate-metadata").status_code == 404

        r = client.post("/videos/1/generate-metadata")
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["titles"][0].startswith("158-Year-Old Bank")
        assert body["tags"] == ["lehman", "2008 crisis"]
        assert seen == {"topic": "Lehman Brothers collapse", "language": "te-IN",
                        "channel_name": "Telugu Docs"}

        # SEO provider failure -> 502 with the reason
        r = client.post("/videos/2/generate-metadata")
        assert r.status_code == 502 and "Claude unavailable" in r.json()["detail"]
    finally:
        app.dependency_overrides.pop(get_db, None)


@pytest.mark.skipif(
    os.environ.get("FS_RUN_DB_TESTS") != "1",
    reason="set FS_RUN_DB_TESTS=1 with a migrated test DB to run",
)
def test_thumbnail_and_strip_endpoints(monkeypatch):
    import asyncio

    import app.routers.videos as videos_router
    from app.db import AsyncSessionLocal
    from app.models import Scene
    from app.storage import get_storage

    async def fake_compose(base, title):
        assert title
        return b"FAKEJPEGTHUMB"

    monkeypatch.setattr(videos_router, "compose_thumbnail", fake_compose)

    ch = client.post(
        "/channels",
        json={"name": "ThumbCh", "language": "te-IN", "tts_provider": "sarvam", "style_prompt": ""},
    ).json()
    # strip pct validation + persistence
    r = client.patch(f"/channels/{ch['id']}", json={"strip_watermark_pct": 0.5})
    assert r.status_code == 400
    r = client.patch(f"/channels/{ch['id']}", json={"strip_watermark_pct": 0.12})
    assert r.status_code == 200 and abs(r.json()["strip_watermark_pct"] - 0.12) < 1e-9

    v = client.post("/videos", json={"channel_id": ch["id"], "topic": "Thumb topic"}).json()
    storage = get_storage()

    async def add_scene():
        async with AsyncSessionLocal() as s:
            storage.put_bytes(f"videos/{v['id']}/visuals/001.jpg", b"IMG", "image/jpeg")
            s.add(
                Scene(
                    video_id=v["id"],
                    order=1,
                    narration="n",
                    visual_prompt="p",
                    visual_url=f"/files/videos/{v['id']}/visuals/001.jpg",
                )
            )
            await s.commit()

    asyncio.run(add_scene())
    r = client.post(f"/videos/{v['id']}/generate-thumbnail", json={})
    assert r.status_code == 200 and r.json()["thumbnail_url"], r.text
    assert storage.read_bytes(r.json()["thumbnail_url"].removeprefix("/files/")) == b"FAKEJPEGTHUMB"
