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


def test_burned_subtitles_match_render_timeline(tmp_path: Path):
    """Two scenes + script-aligned SRT burned in: render succeeds and the
    final length equals the subtitle timeline (voice + tail per scene)."""
    from app.render.assemble import duration
    from app.services.subtitles import TAIL, build_ass, build_cues, build_srt

    proj = tmp_path / "proj"
    (proj / "visuals").mkdir(parents=True)
    (proj / "audio").mkdir(parents=True)
    entries, timed = [], []
    for i, (secs, text) in enumerate([(1.2, "ఇస్రో కథ. Hello."), (0.9, "Second scene.")], start=1):
        (proj / "visuals" / f"{i:03d}.png").write_bytes(make_png(rgb=(40 * i, 90, 160)))
        (proj / "audio" / f"{i:03d}.wav").write_bytes(make_wav(seconds=secs))
        entries.append({"id": i, "visual": f"visuals/{i:03d}.png", "audio": f"audio/{i:03d}.wav"})
        timed.append((text, duration(proj / "audio" / f"{i:03d}.wav")))
    (proj / "scenes.json").write_text(json.dumps(entries))
    (proj / "subtitles.srt").write_text(build_srt(timed), encoding="utf-8")
    (proj / "subtitles.ass").write_text(build_ass(timed, "Noto Sans Telugu"), encoding="utf-8")

    result = assemble(project_dir=str(proj), burn_subs=True, font="Noto Sans Telugu")
    final_len = duration(Path(result["final"]))
    expected = sum(d + TAIL for _, d in timed)
    assert abs(final_len - expected) < 0.15
    assert build_cues(timed)[-1][1] <= final_len + 0.05
