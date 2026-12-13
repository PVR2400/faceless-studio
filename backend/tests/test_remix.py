"""Quick music remix tests: real ffmpeg mux + DB endpoint/worker flow."""
import io
import math
import os
import shutil
import struct
import subprocess
import wave

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.workers.remix_job import _mux

client = TestClient(app)
FF = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def make_wav(freq=440, seconds=2.0):
    buf = io.BytesIO()
    frames = b"".join(
        struct.pack("<h", int(12000 * math.sin(2 * math.pi * freq * i / 22050)))
        for i in range(int(seconds * 22050))
    )
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(22050)
        w.writeframes(frames)
    return buf.getvalue()


def _make_final(path):
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=orange:s=320x180:d=2",
         "-f", "lavfi", "-i", "sine=frequency=220:d=2",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(path)],
        capture_output=True, timeout=120, check=True,
    )
    return path


def _has_audio(path):
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a:0",
         "-show_entries", "stream=codec_name", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, timeout=60,
    )
    return "aac" in r.stdout


@pytest.mark.skipif(not FF, reason="ffmpeg/ffprobe not on PATH")
def test_mux_add_and_remove_music(tmp_path):
    final_in = _make_final(tmp_path / "final.mp4")
    voice = tmp_path / "001.wav"
    voice.write_bytes(make_wav(440, 2.0))
    music = tmp_path / "music.wav"
    music.write_bytes(make_wav(300, 2.0))

    out_add = tmp_path / "out_add.mp4"
    _mux(final_in, out_add, [voice], music, 0.22)
    assert out_add.exists() and out_add.stat().st_size > 1000 and _has_audio(out_add)

    out_rm = tmp_path / "out_rm.mp4"
    _mux(final_in, out_rm, [voice], None, 0.22)
    assert out_rm.exists() and out_rm.stat().st_size > 1000 and _has_audio(out_rm)


@pytest.mark.skipif(
    os.environ.get("FS_RUN_DB_TESTS") != "1",
    reason="set FS_RUN_DB_TESTS=1 with a migrated test DB to run",
)
def test_remix_endpoints_and_worker(monkeypatch):
    import asyncio

    import app.workers.remix_job as remix_mod
    from app.db import AsyncSessionLocal
    from app.models import Scene
    from app.storage import get_storage

    ch = client.post(
        "/channels",
        json={"name": "RemixCh", "language": "te-IN", "tts_provider": "sarvam", "style_prompt": ""},
    ).json()
    v = client.post("/videos", json={"channel_id": ch["id"], "topic": "Remix topic"}).json()

    # no final yet -> 409
    assert client.post(f"/videos/{v['id']}/remix-music", json={"action": "add"}).status_code == 409

    storage = get_storage()
    storage.put_bytes(f"videos/{v['id']}/final.mp4", b"FAKEFINAL", "video/mp4")
    storage.put_bytes(f"videos/{v['id']}/audio/001.wav", make_wav(), "audio/wav")

    async def setup():
        async with AsyncSessionLocal() as s:
            s.add(Scene(video_id=v["id"], order=1, narration="n", visual_prompt="p",
                        audio_url=f"/files/videos/{v['id']}/audio/001.wav"))
            from app.models import Video

            vid = await s.get(Video, v["id"])
            vid.final_url = f"/files/videos/{v['id']}/final.mp4"
            await s.commit()

    asyncio.run(setup())

    # add without music anywhere -> 400
    assert client.post(f"/videos/{v['id']}/remix-music", json={"action": "add"}).status_code == 400

    # set video music via upload endpoint
    r = client.post(f"/videos/{v['id']}/music", files={"file": ("m.mp3", b"MP3", "audio/mpeg")})
    assert r.status_code == 200, r.text

    calls = {}

    def fake_mux(video_in, out, scene_files, music_file, volume, trim_seconds=None):
        calls["music"] = music_file
        calls["volume"] = volume
        out.write_bytes(b"REMIXED" * 100)

    monkeypatch.setattr(remix_mod, "_mux", fake_mux)
    r = client.post(f"/videos/{v['id']}/remix-music", json={"action": "add"})
    assert r.status_code == 202, r.text
    remix_mod.run_remix_job(r.json()["job_id"], "add")
    assert calls["music"] is not None and calls["volume"] == 0.22

    # remove mode
    r = client.post(f"/videos/{v['id']}/remix-music", json={"action": "remove"})
    assert r.status_code == 202
    remix_mod.run_remix_job(r.json()["job_id"], "remove")
    assert calls["music"] is None
