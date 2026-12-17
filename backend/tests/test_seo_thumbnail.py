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
    assert "crop=iw:ih*0.880" in motion_filter("zoom_in", 90, 0.12)
    assert "crop=" not in motion_filter("zoom_in", 90, 0.0).split("zoompan")[-1].split("fps=")[-1]


def test_generate_metadata_mocked(monkeypatch):
    import app.routers.videos as videos_router
    from app.services.claude_client import SeoResult

    async def fake_seo(topic, script, language="te-IN", channel_name=""):
        assert "Lehman" in topic
        return SeoResult(
            titles=["158-Year-Old Bank Died Overnight! | Lehman Story"],
            description="Hook line.\n\nBody text.\n\n#finance #telugu",
            tags=["lehman", "2008 crisis"],
        )

    monkeypatch.setattr(videos_router, "generate_seo_metadata", fake_seo)
    # Video may not exist in DB-less unit run: endpoint should 404 gracefully, not 500.
    r = client.post("/videos/999999/generate-metadata")
    assert r.status_code in (404, 502)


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
