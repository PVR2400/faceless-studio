"""Real FFmpeg assemble() smoke test (skipped when ffmpeg is absent)."""
import json
import math
import shutil
import struct
import wave
import zlib
from pathlib import Path

import pytest

from app.render.assemble import assemble

pytestmark = pytest.mark.skipif(
    not (shutil.which("ffmpeg") and shutil.which("ffprobe")),
    reason="ffmpeg/ffprobe not on PATH",
)


def make_png(w=64, h=64, rgb=(200, 100, 50)) -> bytes:
    def chunk(typ, data):
        return (
            struct.pack(">I", len(data))
            + typ
            + data
            + struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF)
        )

    raw = b"".join(b"\x00" + bytes(rgb) * w for _ in range(h))
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


def make_wav(seconds=0.6, rate=22050) -> bytes:
    import io

    buf = io.BytesIO()
    frames = b"".join(
        struct.pack("<h", int(9000 * math.sin(2 * math.pi * 440 * i / rate)))
        for i in range(int(seconds * rate))
    )
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(frames)
    return buf.getvalue()


def test_assemble_image_scene_with_short(tmp_path: Path):
    proj = tmp_path / "proj"
    (proj / "visuals").mkdir(parents=True)
    (proj / "audio").mkdir(parents=True)
    (proj / "visuals" / "001.png").write_bytes(make_png())
    (proj / "audio" / "001.wav").write_bytes(make_wav())
    (proj / "scenes.json").write_text(
        json.dumps(
            [
                {
                    "id": 1,
                    "visual": "visuals/001.png",
                    "audio": "audio/001.wav",
                    "motion": "zoom_in",
                }
            ]
        )
    )
    result = assemble(project_dir=str(proj), short_seconds=1)
    assert Path(result["final"]).stat().st_size > 1000
    assert Path(result["short"]).stat().st_size > 1000
