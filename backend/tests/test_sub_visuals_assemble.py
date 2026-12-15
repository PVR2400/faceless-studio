"""Real FFmpeg: multi-visual scene (sub-shots with crossfades) render."""
import io
import json
import math
import shutil
import struct
import subprocess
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


def make_wav(seconds=2.4, rate=22050) -> bytes:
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


def _duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
         "-of", "json", str(path)],
        capture_output=True, text=True, check=True,
    )
    return float(json.loads(out.stdout)["format"]["duration"])


def test_multi_visual_scene_renders_full_duration(tmp_path: Path):
    proj = tmp_path / "proj"
    (proj / "visuals").mkdir(parents=True)
    (proj / "audio").mkdir(parents=True)
    colors = [(200, 60, 40), (40, 180, 80), (60, 80, 220)]
    visuals = []
    for j, rgb in enumerate(colors):
        name = f"001_s{j}.png"
        (proj / "visuals" / name).write_bytes(make_png(rgb=rgb))
        visuals.append({"path": f"visuals/{name}", "weight": 10})
    (proj / "audio" / "001.wav").write_bytes(make_wav(seconds=2.4))
    (proj / "scenes.json").write_text(
        json.dumps([{"id": 1, "visual": "visuals/001_s0.png",
                     "audio": "audio/001.wav", "visuals": visuals}])
    )
    outputs = assemble(str(proj))
    final = Path(outputs["final"])
    assert final.exists() and final.stat().st_size > 10000
    dur = _duration(final)
    # narration 2.4s + 0.35s tail, crossfades must not eat the runtime
    assert 2.3 < dur < 3.4, dur


def test_single_visual_scene_still_works(tmp_path: Path):
    proj = tmp_path / "proj"
    (proj / "visuals").mkdir(parents=True)
    (proj / "audio").mkdir(parents=True)
    (proj / "visuals" / "001.png").write_bytes(make_png())
    (proj / "audio" / "001.wav").write_bytes(make_wav(seconds=1.2))
    (proj / "scenes.json").write_text(
        json.dumps([{"id": 1, "visual": "visuals/001.png",
                     "audio": "audio/001.wav", "motion": "zoom_in"}])
    )
    outputs = assemble(str(proj))
    assert Path(outputs["final"]).exists()
    assert 1.2 < _duration(Path(outputs["final"])) < 2.2


def test_multi_visual_with_gif_subs_completes(tmp_path: Path):
    """Regression: GIF subclips through the xfade path must terminate quickly
    (a production render hung >1h with no ffmpeg timeout)."""
    proj = tmp_path / "proj"
    (proj / "visuals").mkdir(parents=True)
    (proj / "audio").mkdir(parents=True)
    visuals = []
    for j, color in enumerate(("red", "blue")):
        name = f"001_s{j}.gif"
        subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", f"color=c={color}:s=64x64:d=1.5:r=10", str(proj / "visuals" / name)],
            capture_output=True, check=True, timeout=60,
        )
        visuals.append({"path": f"visuals/{name}", "weight": 10})
    (proj / "audio" / "001.wav").write_bytes(make_wav(seconds=2.4))
    (proj / "scenes.json").write_text(
        json.dumps([{"id": 1, "visual": "visuals/001_s0.gif",
                     "audio": "audio/001.wav", "visuals": visuals}])
    )
    outputs = assemble(str(proj))
    final = Path(outputs["final"])
    assert final.exists()
    assert 2.3 < _duration(final) < 3.4


def test_assemble_reports_scene_progress(tmp_path: Path):
    proj = tmp_path / "proj"
    (proj / "visuals").mkdir(parents=True)
    (proj / "audio").mkdir(parents=True)
    (proj / "visuals" / "001.png").write_bytes(make_png())
    (proj / "visuals" / "002.png").write_bytes(make_png(rgb=(40, 180, 80)))
    (proj / "audio" / "001.wav").write_bytes(make_wav(seconds=0.8))
    (proj / "audio" / "002.wav").write_bytes(make_wav(seconds=0.8))
    (proj / "scenes.json").write_text(
        json.dumps([
            {"id": 1, "visual": "visuals/001.png", "audio": "audio/001.wav", "motion": "zoom_in"},
            {"id": 2, "visual": "visuals/002.png", "audio": "audio/002.wav", "motion": "zoom_out"},
        ])
    )
    calls = []
    outputs = assemble(
        str(proj),
        on_progress=lambda done, total, sid=None, phase=None: calls.append((done, total, sid, phase)),
    )
    assert Path(outputs["final"]).exists()
    scene_calls = [(d, t, s) for d, t, s, p in calls if s is not None]
    assert scene_calls == [(1, 2, 1), (2, 2, 2)]
    phase_calls = [p for *_, p in calls if p is not None]
    assert phase_calls and max(phase_calls) >= 96


def test_recommended_shot_count_scales_to_four():
    from app.workers.render_job import recommended_shot_count

    assert recommended_shot_count(120) == 1      # 2 min -> 1 curiosity shot
    assert recommended_shot_count(300) == 2      # 5 min
    assert recommended_shot_count(450) == 3      # 7.5 min
    assert recommended_shot_count(600) == 4      # 10 min -> 4 (the agreed default)
    assert recommended_shot_count(3600) == 4     # capped at 4


def test_plan_social_shots_snaps_to_scene_boundaries():
    from app.workers.render_job import plan_social_shots

    durations = [10.0] * 13  # 13 scenes x 10s = 130s
    ranges = plan_social_shots(durations, 4)
    assert ranges[0][0] == 0 and ranges[-1][1] == 13
    assert all(ranges[i][1] == ranges[i + 1][0] for i in range(len(ranges) - 1))
    lens = [sum(durations[a:b]) for a, b in ranges]
    assert all(20 <= x <= 45 for x in lens), lens
    # count clamped to scene count; degenerate inputs safe
    assert len(plan_social_shots(durations, 99)) == 13
    assert plan_social_shots([], 4) == []
    assert plan_social_shots(durations, 0) == []


def test_assemble_reuses_cached_scene_segments(tmp_path: Path):
    """Render-resume: second assemble reuses saved segments, no re-render."""
    import shutil as _shutil

    def build_proj(name):
        proj = tmp_path / name
        (proj / "visuals").mkdir(parents=True)
        (proj / "audio").mkdir(parents=True)
        (proj / "visuals" / "001.png").write_bytes(make_png())
        (proj / "visuals" / "002.png").write_bytes(make_png(rgb=(40, 180, 80)))
        (proj / "audio" / "001.wav").write_bytes(make_wav(seconds=0.8))
        (proj / "audio" / "002.wav").write_bytes(make_wav(seconds=0.8))
        (proj / "scenes.json").write_text(json.dumps([
            {"id": 1, "visual": "visuals/001.png", "audio": "audio/001.wav", "motion": "zoom_in"},
            {"id": 2, "visual": "visuals/002.png", "audio": "audio/002.wav", "motion": "zoom_out"},
        ]))
        return proj

    saved = {}
    proj1 = build_proj("p1")
    assemble(str(proj1), on_scene_rendered=lambda i, p, d: saved.__setitem__(i, Path(p).read_bytes()))
    assert set(saved) == {0, 1}

    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    reuse = {}
    for i, data in saved.items():
        dest = cache_dir / f"scene_{i}.mp4"
        dest.write_bytes(data)
        reuse[i] = dest

    rerendered = []
    proj2 = build_proj("p2")
    outputs = assemble(
        str(proj2),
        reuse_scenes=reuse,
        on_scene_rendered=lambda i, p, d: rerendered.append(i),
    )
    assert Path(outputs["final"]).exists()
    assert rerendered == []  # nothing re-rendered


def test_scene_cache_key_sensitivity(tmp_path: Path):
    from app.workers.render_job import _scene_cache_key

    f = tmp_path / "a.wav"
    f.write_bytes(b"hello world")
    k1 = _scene_cache_key([f], {"v": 1, "strip": 0.15})
    assert k1 == _scene_cache_key([f], {"v": 1, "strip": 0.15})
    assert k1 != _scene_cache_key([f], {"v": 1, "strip": 0.0})
    f.write_bytes(b"hello worle")
    assert k1 != _scene_cache_key([f], {"v": 1, "strip": 0.15})
