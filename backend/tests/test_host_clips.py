"""The creator's recorded clips (intro / engagement / outro) in facts videos."""
import shutil
import subprocess
from pathlib import Path

import pytest

from app.services.host_clips import (clip_lang, dump_clips, engage_after, load_clips, pick_clips,
                                     plan_host_scenes)


def _clip(i, slot, lang="te"):
    return {"id": f"c{i}", "slot": slot, "lang": lang, "key": f"k{i}", "url": f"/files/k{i}.mp4",
            "duration": 6.0, "text": f"line {i}", "label": ""}


LIB = [_clip(1, "intro"), _clip(2, "engage"), _clip(3, "engage"), _clip(4, "outro"),
       _clip(5, "intro", "en"), _clip(6, "outro", "en")]


def test_load_drops_bad_entries_and_roundtrips():
    raw = dump_clips(LIB + [{"slot": "nope", "lang": "te", "url": "x"}, {"slot": "intro", "lang": "te"}, "junk"])
    assert [c["id"] for c in load_clips(raw)] == [c["id"] for c in LIB]
    assert load_clips(None) == [] and load_clips("not json") == []


def test_languages_stay_separate():
    assert clip_lang("te-IN") == "te" and clip_lang("en-IN") == "en" and clip_lang(None) == "te"
    te = pick_clips(LIB, "te", seed=3)
    assert te["intro"]["id"] == "c1" and te["outro"]["id"] == "c4"
    assert sorted(c["id"] for c in te["engage"]) == ["c2", "c3"]
    en = pick_clips(LIB, "en", seed=3)
    assert en["intro"]["id"] == "c5" and en["engage"] == [] and en["outro"]["id"] == "c6"


def test_engagement_breaks_never_after_last_fact():
    assert engage_after(7) == [2, 5]
    assert engage_after(10) == [2, 5, 8]
    assert engage_after(5) == [2]
    assert all(k < n for n in range(5, 16) for k in engage_after(n))


def _units(n_facts):
    units = [{"narration": "hook", "slide": 0, "reveal": 0, "show": "T"}]
    for f in range(n_facts):
        for r in (1, 2):
            units.append({"narration": f"f{f}.{r}", "slide": f + 1, "reveal": r, "show": "x"})
    units.append({"narration": "recap", "slide": n_facts + 1, "reveal": 1, "show": "r"})
    return units


def test_plan_places_intro_engagement_and_outro():
    picked = pick_clips(LIB, "te", seed=1)
    out = plan_host_scenes(_units(7), list(range(1, 8)), picked)
    hosts = [(i, u["slot"]) for i, u in enumerate(out) if "host" in u]
    assert out[0]["slot"] == "intro" and out[-1]["slot"] == "outro"
    engage = [i for i, s in hosts if s == "engage"]
    assert len(engage) == 2
    # Each engagement clip follows the last unit of facts 2 and 5 (slides 2 and 5).
    assert [out[i - 1]["slide"] for i in engage] == [2, 5]
    assert out[engage[0] + 1]["slide"] == 3
    assert len([u for u in out if "host" not in u]) == len(_units(7))


def test_plan_without_clips_is_unchanged():
    units = _units(7)
    assert plan_host_scenes(units, list(range(1, 8)), {"intro": None, "engage": [], "outro": None}) == units


def test_one_engagement_clip_repeats_at_most_twice():
    picked = {"intro": None, "engage": [_clip(2, "engage")], "outro": None}
    out = plan_host_scenes(_units(12), list(range(1, 13)), picked)
    assert sum(1 for u in out if "host" in u) == 2


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
def test_render_host_clip_vertical_phone_video(tmp_path: Path):
    from app.render.assemble import H, TAIL, W, duration, render_scene

    clip = tmp_path / "clip.mp4"
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc=size=720x1280:rate=30:duration=2",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-shortest",
                    "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", str(clip)],
                   check=True, capture_output=True)
    out, dur = render_scene(tmp_path, {"id": 1, "motion": "host", "visual": "clip.mp4", "audio": "clip.mp4"},
                            0, tmp_path, 28)
    assert abs(dur - (2 + TAIL)) < 0.2
    assert abs(duration(out) - dur) < 0.25
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height",
                            "-of", "csv=p=0", str(out)], capture_output=True, text=True).stdout
    assert f"video,{W},{H}" in probe.replace("\r", "") or f"{W},{H},video" in probe or str(W) in probe
    assert "audio" in probe


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
def test_upload_check_needs_sound(tmp_path: Path):
    from fastapi import HTTPException

    from app.routers.channels import _check_clip

    silent = tmp_path / "silent.mp4"
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=30:duration=1.5",
                    "-c:v", "libx264", "-preset", "ultrafast", str(silent)], check=True, capture_output=True)
    with pytest.raises(HTTPException) as e:
        _check_clip(silent)
    assert "no sound" in e.value.detail
    voiced = tmp_path / "voiced.mp4"
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=30:duration=1.5",
                    "-f", "lavfi", "-i", "sine=duration=1.5", "-shortest", "-c:v", "libx264",
                    "-preset", "ultrafast", "-c:a", "aac", str(voiced)], check=True, capture_output=True)
    assert 1.3 < _check_clip(voiced) < 1.8
    junk = tmp_path / "junk.mp4"
    junk.write_bytes(b"not a video")
    with pytest.raises(HTTPException):
        _check_clip(junk)
