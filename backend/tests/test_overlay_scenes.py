"""Overlay (ad/promo) + scene add/remove tests."""
import os

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.render.assemble import OVERLAY_POSITIONS, build_ticker_filter

client = TestClient(app)


def test_ticker_filter_and_positions():
    s = build_ticker_filter("Subscribe now: daily videos")
    assert "mod(t*150" in s and "box=1" in s and "fontsize=34" in s
    assert OVERLAY_POSITIONS["bottom-right"] == "W-w-24:H-h-24"
    assert OVERLAY_POSITIONS["top-left"] == "24:24"


@pytest.mark.skipif(
    os.environ.get("FS_RUN_DB_TESTS") != "1",
    reason="set FS_RUN_DB_TESTS=1 with a migrated test DB to run",
)
def test_add_remove_scene_renumbers():
    ch = client.post(
        "/channels",
        json={"name": "SceneCh", "language": "te-IN", "tts_provider": "sarvam", "style_prompt": ""},
    ).json()
    v = client.post("/videos", json={"channel_id": ch["id"], "topic": "Scene ops"}).json()

    import asyncio

    from app.db import AsyncSessionLocal
    from app.models import Scene

    async def add2():
        async with AsyncSessionLocal() as s:
            s.add_all([
                Scene(video_id=v["id"], order=1, narration="one", visual_prompt="p1"),
                Scene(video_id=v["id"], order=2, narration="two", visual_prompt="p2"),
            ])
            await s.commit()

    asyncio.run(add2())
    detail = client.get(f"/videos/{v['id']}").json()
    first = detail["scenes"][0]

    r = client.post(f"/videos/{v['id']}/scenes", json={"after_scene_id": first["id"]})
    assert r.status_code == 201, r.text
    assert r.json()["order"] == 2
    detail = client.get(f"/videos/{v['id']}").json()
    assert [s["order"] for s in detail["scenes"]] == [1, 2, 3]
    assert detail["scenes"][1]["id"] == r.json()["id"]

    r = client.delete(f"/scenes/{r.json()['id']}")
    assert r.status_code == 204
    detail = client.get(f"/videos/{v['id']}").json()
    assert [s["order"] for s in detail["scenes"]] == [1, 2]
    assert [s["narration"] for s in detail["scenes"]] == ["one", "two"]


@pytest.mark.skipif(
    os.environ.get("FS_RUN_DB_TESTS") != "1",
    reason="set FS_RUN_DB_TESTS=1 with a migrated test DB to run",
)
def test_render_job_resolves_channel_overlay(monkeypatch):
    import asyncio
    import io
    import wave as wav_mod
    from pathlib import Path

    import app.workers.render_job as rj
    from app.db import AsyncSessionLocal
    from app.models import Scene
    from app.storage import get_storage

    def make_wav():
        buf = io.BytesIO()
        with wav_mod.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(22050)
            w.writeframes(b"\x00\x00" * 2205)
        return buf.getvalue()

    ch = client.post(
        "/channels",
        json={"name": "OverlayCh", "language": "te-IN", "tts_provider": "sarvam", "style_prompt": ""},
    ).json()
    r = client.patch(
        f"/channels/{ch['id']}",
        json={"overlay_type": "scroll", "overlay_text": "Promo text"},
    )
    assert r.status_code == 200, r.text

    v = client.post("/videos", json={"channel_id": ch["id"], "topic": "Overlay render"}).json()
    storage = get_storage()

    async def setup():
        async with AsyncSessionLocal() as s:
            storage.put_bytes(f"videos/{v['id']}/audio/001.wav", make_wav(), "audio/wav")
            storage.put_bytes(f"videos/{v['id']}/visuals/001.jpg", b"IMG", "image/jpeg")
            s.add(
                Scene(
                    video_id=v["id"],
                    order=1,
                    narration="n",
                    visual_prompt="p",
                    audio_url=f"/files/videos/{v['id']}/audio/001.wav",
                    visual_url=f"/files/videos/{v['id']}/visuals/001.jpg",
                )
            )
            await s.commit()

    asyncio.run(setup())
    seen = {}

    def fake_assemble(project_dir, **kw):
        seen.update(kw)
        out = Path(project_dir) / "out"
        out.mkdir(parents=True, exist_ok=True)
        (out / "final.mp4").write_bytes(b"FINAL" * 50)
        return {"final": str(out / "final.mp4")}

    monkeypatch.setattr(rj, "assemble_project", fake_assemble)
    r = client.post(f"/videos/{v['id']}/render")
    assert r.status_code == 202, r.text
    rj.run_render_job(r.json()["job_id"])
    items = seen.get("overlay_items") or []
    assert items and items[0]["kind"] == "scroll" and items[0]["text"] == "Promo text", seen


def test_playlist_parse_and_normalize():
    from app.services.overlay import effective_items, normalize_playlist_raw, parse_playlist

    items = parse_playlist(
        '[{"kind":"scroll","text":"Sale","seconds":45},'
        '{"kind":"image","image_url":"/files/x.png","seconds":60},'
        '{"kind":"bogus"}]'
    )
    assert [i["kind"] for i in items] == ["scroll", "image"]
    assert items[0]["seconds"] == 60  # rounded up to multiple of 30

    norm = normalize_playlist_raw('[{"kind":"text","text":"Hi","seconds":10}]')
    assert norm and '"seconds": 30' in norm

    ch_like = type("C", (), {"overlay_playlist": '[{"kind":"text","text":"Chan","seconds":30}]',
                             "overlay_type": None, "overlay_text": None,
                             "overlay_image_url": None, "overlay_position": None})()
    v_like = type("V", (), {"overlay_playlist": None, "overlay_type": None,
                             "overlay_text": None, "overlay_image_url": None,
                             "overlay_position": None})()
    assert effective_items(v_like, ch_like)[0]["text"] == "Chan"


def test_scorebug_filter():
    from app.render.assemble import build_scorebug_filter

    s = build_scorebug_filter("LIVE 7 PM", "top-left")
    assert "fontsize=30" in s and "box=1" in s
    assert "x='24'" in s and "y='24'" in s
    s2 = build_scorebug_filter("LIVE", "bottom-right")
    assert "w-tw-24" in s2 and "h-th-24" in s2


@pytest.mark.skipif(
    os.environ.get("FS_RUN_DB_TESTS") != "1",
    reason="set FS_RUN_DB_TESTS=1 with a migrated test DB to run",
)
def test_quick_overlay_apply_and_remove(monkeypatch):
    import app.workers.overlay_job as ov_job
    from app.storage import get_storage

    def fake_apply(video_in, out, items):
        assert items and items[0]["kind"] == "text"
        out.write_bytes(b"WITHADS" * 100)

    monkeypatch.setattr(ov_job, "_apply_overlays", fake_apply)
    storage = get_storage()

    ch = client.post(
        "/channels",
        json={"name": "QuickAdCh", "language": "te-IN", "tts_provider": "sarvam", "style_prompt": ""},
    ).json()
    client.patch(
        f"/channels/{ch['id']}",
        json={"overlay_playlist": '[{"kind":"text","text":"Score bug ad","style":"scorebug","position":"top-left","seconds":30}]'},
    )
    v = client.post("/videos", json={"channel_id": ch["id"], "topic": "Quick ad topic"}).json()

    # no final yet -> 409
    assert client.post(f"/videos/{v['id']}/overlay-quick", json={"action": "apply"}).status_code == 409

    storage.put_bytes(f"videos/{v['id']}/final.mp4", b"CLEANVIDEO", "video/mp4")
    # Simulate a post-fix full render: trustworthy clean master exists
    storage.put_bytes(f"videos/{v['id']}/final_clean.mp4", b"CLEANVIDEO", "video/mp4")
    client.patch(f"/videos/{v['id']}", json={})  # no-op keep session warm
    import asyncio as _a

    async def set_final():
        from app.db import AsyncSessionLocal
        from app.models import Video

        async with AsyncSessionLocal() as s:
            vid = await s.get(Video, v["id"])
            vid.final_url = f"/files/videos/{v['id']}/final.mp4"
            await s.commit()

    _a.run(set_final())

    r = client.post(f"/videos/{v['id']}/overlay-quick", json={"action": "apply"})
    assert r.status_code == 202, r.text
    ov_job.run_overlay_job(r.json()["job_id"], "apply")
    # clean master saved + final replaced
    assert storage.read_bytes(f"videos/{v['id']}/final_clean.mp4") == b"CLEANVIDEO"
    assert storage.read_bytes(f"videos/{v['id']}/final.mp4").startswith(b"WITHADS")

    r = client.post(f"/videos/{v['id']}/overlay-quick", json={"action": "remove"})
    assert r.status_code == 202, r.text
    ov_job.run_overlay_job(r.json()["job_id"], "remove")
    assert storage.read_bytes(f"videos/{v['id']}/final.mp4") == b"CLEANVIDEO"


@pytest.mark.skipif(
    os.environ.get("FS_RUN_DB_TESTS") != "1",
    reason="set FS_RUN_DB_TESTS=1 with a migrated test DB to run",
)
def test_render_skips_music_when_disabled(monkeypatch):
    import asyncio
    import io
    import wave as wav_mod
    from pathlib import Path

    import app.workers.render_job as rj
    from app.db import AsyncSessionLocal
    from app.models import Scene
    from app.storage import get_storage

    def make_wav():
        buf = io.BytesIO()
        with wav_mod.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(22050)
            w.writeframes(b"\x00\x00" * 2205)
        return buf.getvalue()

    ch = client.post(
        "/channels",
        json={"name": "MusicOffCh", "language": "te-IN", "tts_provider": "sarvam", "style_prompt": ""},
    ).json()
    storage = get_storage()
    storage.put_bytes(f"channels/{ch['id']}/music.mp3", b"CHANMUSIC", "audio/mpeg")
    client.patch(f"/channels/{ch['id']}", json={"music_url": f"/files/channels/{ch['id']}/music.mp3"})

    v = client.post("/videos", json={"channel_id": ch["id"], "topic": "Music off render"}).json()
    r = client.patch(f"/videos/{v['id']}", json={"music_enabled": False})
    assert r.status_code == 200 and r.json()["music_enabled"] is False, r.text

    async def setup():
        async with AsyncSessionLocal() as s:
            storage.put_bytes(f"videos/{v['id']}/audio/001.wav", make_wav(), "audio/wav")
            storage.put_bytes(f"videos/{v['id']}/visuals/001.jpg", b"IMG", "image/jpeg")
            s.add(Scene(video_id=v["id"], order=1, narration="n", visual_prompt="p",
                        audio_url=f"/files/videos/{v['id']}/audio/001.wav",
                        visual_url=f"/files/videos/{v['id']}/visuals/001.jpg"))
            await s.commit()

    asyncio.run(setup())
    seen = {}

    def fake_assemble(project_dir, **kw):
        seen["has_music_file"] = (Path(project_dir) / "music.mp3").exists()
        out = Path(project_dir) / "out"
        out.mkdir(parents=True, exist_ok=True)
        (out / "final.mp4").write_bytes(b"FINAL" * 50)
        return {"final": str(out / "final.mp4")}

    monkeypatch.setattr(rj, "assemble_project", fake_assemble)
    r = client.post(f"/videos/{v['id']}/render")
    assert r.status_code == 202, r.text
    rj.run_render_job(r.json()["job_id"])
    assert seen["has_music_file"] is False


def test_finish_returns_clean_master_with_overlays(tmp_path):
    """Real assemble: with overlay items, a clean master file is also produced."""
    import json
    import shutil
    from pathlib import Path

    from app.render.assemble import _WATERMARK_FONT_CANDIDATES, assemble

    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        pytest.skip("ffmpeg not available")
    if not any(Path(c).exists() for c in _WATERMARK_FONT_CANDIDATES):
        pytest.skip("no bold font found for drawtext on this system")

    proj = tmp_path / "proj"
    (proj / "visuals").mkdir(parents=True)
    (proj / "audio").mkdir(parents=True)

    def _png(w=320, h=180):
        import struct
        import zlib

        def chunk(tp, d):
            return struct.pack(">I", len(d)) + tp + d + struct.pack(">I", zlib.crc32(tp + d) & 0xFFFFFFFF)

        raw = b"".join(b"\x00" + bytes((180, 90, 40)) * w for _ in range(h))
        return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")

    (proj / "visuals" / "001.png").write_bytes(_png())
    (proj / "audio" / "001.wav").write_bytes(make_wav_bytes())
    (proj / "scenes.json").write_text(json.dumps(
        [{"id": 1, "visual": "visuals/001.png", "audio": "audio/001.wav", "motion": "zoom_in"}]
    ))
    result = assemble(
        project_dir=str(proj),
        overlay_items=[{"kind": "scroll", "text": "Subscribe now", "seconds": 30}],
    )
    assert Path(result["final"]).stat().st_size > 1000
    assert result.get("clean") and Path(result["clean"]).exists()
    assert Path(result["clean"]).stat().st_size > 1000


def test_text_layer_keeps_drawtext_for_latin_and_sprites_indic(tmp_path):
    import shutil

    from app.render.assemble import (
        build_ticker_filter,
        build_watermark_filter,
        needs_shaping,
        text_layer,
    )

    assert not needs_shaping("Subscribe now 7 PM")
    assert needs_shaping("తెలుగు")
    assert needs_shaping("हिंदी")
    # Latin text: unchanged drawtext filter, no extra source
    assert text_layer("ticker", "Subscribe", "bottom", tmp_path, "a") == (
        [], build_ticker_filter("Subscribe", "bottom"))
    assert text_layer("watermark", "Brand", "", tmp_path, "w", motion=True) == (
        [], build_watermark_filter("Brand", True))

    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg not available")
    pre, flt = text_layer("ticker", "సబ్‌స్క్రైబ్ చేయండి", "bottom", tmp_path, "t0")
    assert len(pre) == 1 and pre[0].startswith("movie=") and pre[0].endswith("[tx_t0]")
    assert flt.startswith("[tx_t0]overlay=") and "W-mod(t*150,W+w)" in flt and "H-h-64" in flt
    assert (tmp_path / "text_t0.png").stat().st_size > 500


def test_text_sprite_is_tight_and_transparent(tmp_path):
    import shutil
    import subprocess

    from app.render.assemble import render_text_sprite

    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg not available")
    png = tmp_path / "wm.png"
    w, h = render_text_sprite("తెలుగు డాక్స్", "watermark", png)
    assert 60 < w < 600 and 20 < h < 120
    # corner pixel of a watermark (no box) is fully transparent
    raw = subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-i", str(png), "-vf", "crop=1:1:0:0",
         "-f", "rawvideo", "-pix_fmt", "rgba", "-"],
        capture_output=True, check=True,
    ).stdout
    assert len(raw) == 4 and raw[3] < 16


def test_finish_with_telugu_watermark_and_ads(tmp_path):
    """Real assemble: Indic watermark + ticker + banner go through shaped sprites."""
    import json
    import shutil
    from pathlib import Path

    from app.render.assemble import assemble

    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        pytest.skip("ffmpeg not available")
    proj = tmp_path / "proj"
    (proj / "visuals").mkdir(parents=True)
    (proj / "audio").mkdir(parents=True)
    subprocess_png = proj / "visuals" / "001.png"
    import subprocess

    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                    "color=c=0x2a6f97:s=320x180", "-frames:v", "1", str(subprocess_png)],
                   check=True)
    (proj / "audio" / "001.wav").write_bytes(make_wav_bytes())
    (proj / "scenes.json").write_text(json.dumps(
        [{"id": 1, "visual": "visuals/001.png", "audio": "audio/001.wav", "motion": "zoom_in"}]
    ))
    result = assemble(
        project_dir=str(proj),
        watermark_text="తెలుగు డాక్స్",
        watermark_motion=True,
        overlay_items=[
            {"kind": "scroll", "text": "సబ్‌స్క్రైబ్ చేయండి", "seconds": 1},
            {"kind": "text", "text": "బ్లాక్ టైగర్", "seconds": 1, "position": "top"},
        ],
    )
    assert Path(result["final"]).stat().st_size > 1000
    assert result.get("clean") and Path(result["clean"]).exists()


def make_wav_bytes():
    import io
    import math
    import struct
    import wave as wav_mod

    buf = io.BytesIO()
    frames = b"".join(
        struct.pack("<h", int(9000 * math.sin(2 * math.pi * 440 * i / 22050)))
        for i in range(int(1.5 * 22050))
    )
    with wav_mod.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(22050)
        w.writeframes(frames)
    return buf.getvalue()
