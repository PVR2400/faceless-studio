"""Render job worker — assembles the final video via FFmpeg (milestone 5).

Builds a temporary project folder in the layout `assemble.py` expects
(scenes.json + audio/ + visuals/), calls `assemble()`, uploads final.mp4
and short.mp4 to storage, and streams a log summary into the job row.
"""
from __future__ import annotations

import asyncio
import contextlib
import hashlib
import io
import json
import math
import shutil
import subprocess
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.config import settings
from app.db import AsyncSessionLocal
from app.services.lesson_slides import video_language
from app.models import Channel, Job, Video
from app.render.assemble import _WATERMARK_FONT_CANDIDATES
from app.render.assemble import assemble as assemble_project
from app.render.assemble import duration as probe_duration
from app.render.assemble import make_short
from app.services.overlay import effective_items
from app.services.subtitles import build_ass, build_srt, font_for_language
from app.services.thumbnail import compose_thumbnail, generate_base_image
from app.storage import LocalStorage, get_storage


def pad_audio(src: Path, dst: Path, seconds: float) -> None:
    """Copy `src` to a WAV with `seconds` of silence appended."""
    r = subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-af", f"apad=pad_dur={seconds:.2f}",
         "-c:a", "pcm_s16le", str(dst)],
        capture_output=True, text=True, timeout=120,
    )
    if r.returncode != 0 or not dst.exists():
        raise RuntimeError(f"pad failed: {r.stderr[-300:]}")

MAX_ATTEMPTS = 3  # 1 initial try + 2 retries (per SPEC)


def run_render_job(job_id: int, arg: str | None = None) -> None:
    asyncio.run(_run_render_job(job_id, arg))


def recommended_shot_count(total_seconds: float) -> int:
    """4 curiosity shots for videos >=10 min, scaled down for shorter ones
    (roughly one shot per 2.5 minutes, capped at 4)."""
    return min(4, max(1, round(total_seconds / 150)))


def plan_social_shots(scene_durations: list[float], count: int) -> list[tuple[int, int]]:
    """Group consecutive scenes into `count` shots, snapping boundaries to
    the nearest scene cut so no shot starts/ends mid-sentence.
    Returns [(start_scene_idx, end_scene_idx_exclusive), ...]."""
    n = len(scene_durations)
    if n == 0 or count <= 0:
        return []
    count = min(count, n)
    cum = [0.0]
    for d in scene_durations:
        cum.append(cum[-1] + max(0.0, float(d)))
    total = cum[-1]
    bounds = [0]
    for k in range(1, count):
        target = total * k / count
        lo = bounds[-1] + 1
        hi = n - (count - k)
        best = min(range(lo, hi + 1), key=lambda i: abs(cum[i] - target))
        bounds.append(best)
    bounds.append(n)
    return [(bounds[i], bounds[i + 1]) for i in range(count)]


def _encode_social_part(
    src: Path, start: float, dur: float, label: str, out_path: Path, burn_label: bool
) -> bool:
    """One vertical 1080x1920 social clip with optional burned Part label."""
    vf = "crop=ih*9/16:ih,scale=1080:1920,fps=30,format=yuv420p"
    if burn_label:
        font = next((c for c in _WATERMARK_FONT_CANDIDATES if Path(c).exists()), None)
        font_part = f"fontfile={font}:" if font else ""
        vf += (
            f",drawtext={font_part}text='{label}':fontsize=44:fontcolor=white:"
            f"borderw=2:bordercolor=black@0.6:x=w-tw-28:y=36"
        )
    r = subprocess.run(
        ["ffmpeg", "-y", "-ss", f"{start:.3f}", "-i", str(src), "-t", f"{dur:.3f}",
         "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
         "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out_path)],
        capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=1800,
    )
    return r.returncode == 0 and out_path.exists() and out_path.stat().st_size > 0


async def _log(session, job: Job, msg: str) -> None:
    ts = datetime.now(timezone.utc).strftime("%H:%M:%S")
    job.log = ((job.log or "") + f"\n[{ts}] {msg}").strip()
    await session.commit()


def _requeue(job_id: int) -> None:
    import redis
    from rq import Queue

    conn = redis.from_url(settings.REDIS_URL)
    Queue("default", connection=conn).enqueue(
        "app.workers.render_job.run_render_job",
        job_id,
        job_timeout=60 * 60,
        result_ttl=24 * 3600,
    )


async def _fail(session, job: Job, video: Video | None, error: str, retryable: bool = True) -> None:
    job.error = error
    if retryable and job.attempts < MAX_ATTEMPTS:
        job.status = "queued"
        job.finished_at = None
        await _log(session, job, f"Attempt {job.attempts} failed: {error} — retrying")
        _requeue(job.id)
    else:
        job.status = "failed"
        job.finished_at = datetime.now(timezone.utc)
        if video is not None:
            video.status = "failed"
        await _log(session, job, f"Failed: {error}")
        await session.commit()


def _key_from_url(url: str) -> str:
    return url.split("/files/", 1)[-1] if "/files/" in url else url.lstrip("/")


def _scene_cache_key(files: list[Path], params: dict) -> str:
    """Content hash identifying one rendered scene segment: params JSON +
    every input file's bytes, in order. Bump params['v'] / CACHE_VERSION when
    the render filter chain changes to invalidate all entries."""
    h = hashlib.sha256()
    h.update(json.dumps(params, sort_keys=True).encode())
    for f in files:
        h.update(Path(f).name.encode())
        with open(f, "rb") as fh:
            for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                h.update(chunk)
    return f"render-cache/{h.hexdigest()}.mp4"


def _localize(storage, url: str, dest: Path) -> None:
    """Copy/download a stored file into the temp project layout."""
    src = storage.get_path(_key_from_url(url))
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dest)
    if not isinstance(storage, LocalStorage):
        shutil.rmtree(src.parent, ignore_errors=True)


async def _run_render_job(job_id: int, arg: str | None = None) -> None:
    try:
        opts = json.loads(arg or "{}") if isinstance(arg, str) else {}
    except Exception:
        opts = {}
    if not isinstance(opts, dict):
        opts = {}
    async with AsyncSessionLocal() as session:
        job = await session.get(Job, job_id)
        if not job:
            return
        if job.status == "cancelled":
            # Stopped before the worker picked it up: reset stale status, don't render.
            video = await session.get(Video, job.video_id)
            if video is not None and video.status == "rendering":
                video.status = "visuals_ready"
                await session.commit()
            return
        job.status = "running"
        job.attempts += 1
        job.progress = 0
        await session.commit()
        await _log(session, job, f"Generate Video job started (attempt {job.attempts})")

        result = await session.execute(
            select(Video).where(Video.id == job.video_id).options(selectinload(Video.scenes))
        )
        video = result.scalar_one_or_none()
        if not video:
            await _fail(session, job, None, "Video not found", retryable=False)
            return

        scenes = sorted(video.scenes, key=lambda s: s.order)
        if not scenes:
            await _fail(session, job, video, "Video has no scenes", retryable=False)
            return
        missing = [s.order for s in scenes if not s.audio_url or not s.visual_url]
        if missing:
            await _fail(
                session, job, video,
                f"Scenes missing audio/visual: {missing}",
                retryable=False,
            )
            return

        tmpdir = Path(tempfile.mkdtemp(prefix="faceless-render-"))
        try:
            video.status = "visuals_ready"
            await session.commit()
            storage = get_storage()
            audio_dir = tmpdir / "audio"
            visual_dir = tmpdir / "visuals"
            entries = []
            # Lessons: silence after each step so students can read / copy.
            _plesson = None
            if video.kind == "lesson" and video.lesson:
                try:
                    from app.services.lesson_slides import normalize_lesson as _nlp

                    _plesson = _nlp(video.lesson)
                except Exception:
                    _plesson = None
            _paused = 0.0
            _n_panels = sum(1 for _s in scenes if '"panel"' in (getattr(_s, "slide", None) or ""))
            _done_panels = 0
            if _n_panels:
                await _log(session, job, f"Preparing {_n_panels} animation / picture panel(s)…")
            for s in scenes:
                a_ext = Path(_key_from_url(s.audio_url)).suffix or ".wav"
                v_ext = Path(_key_from_url(s.visual_url)).suffix or ".png"
                a_name = f"{s.order:03d}{a_ext}"
                v_name = f"{s.order:03d}{v_ext}"
                _localize(storage, s.audio_url, audio_dir / a_name)
                _localize(storage, s.visual_url, visual_dir / v_name)
                if _plesson and s.slide:
                    try:
                        from app.services.lesson_slides import scene_pause

                        _p = scene_pause(_plesson, json.loads(s.slide))
                        if _p > 0:
                            _padded = f"{s.order:03d}_p.wav"
                            pad_audio(audio_dir / a_name, audio_dir / _padded, _p)
                            a_name = _padded
                            _paused += _p
                    except Exception:
                        pass  # keep the unpadded voice
                entry = {
                    "id": s.order,
                    "visual": f"visuals/{v_name}",
                    "audio": f"audio/{a_name}",
                }
                if s.motion:
                    entry["motion"] = s.motion
                # Whiteboard lessons: ink boxes of the newly written item.
                try:
                    _sl = json.loads(s.slide) if getattr(s, "slide", None) else {}
                except Exception:
                    _sl = {}
                if isinstance(_sl, dict) and _sl.get("write"):
                    entry["write"] = _sl["write"]
                    entry["write_bg"] = _sl.get("bg") or "FBFBF8"
                # Lessons: animated teacher talking in the corner.
                if isinstance(_sl, dict) and _sl.get("teacher"):
                    entry["teacher"] = _sl["teacher"]
                # Lessons: a student in the classroom speaks this line (teacher listens).
                if isinstance(_sl, dict) and _sl.get("student"):
                    entry["student"] = _sl["student"]
                # Facts quiz: question card + 3-2-1 countdown, then the answer card.
                if _plesson is not None and isinstance(_sl, dict) and _sl:
                    from app.services.quiz import QUIZ_SECONDS, quiz_card_png, quiz_digit_png, scene_quiz

                    _qz, _qrev = scene_quiz(_plesson, _sl)
                    if _qz:
                        _qname = f"{s.order:03d}_quiz{'_a' if _qrev else ''}.png"
                        (visual_dir / _qname).write_bytes(
                            quiz_card_png(_qz, _qrev, _plesson.get("language") or "te-IN"))
                        _fx = {"card": f"visuals/{_qname}", "reveal": _qrev}
                        if not _qrev:
                            for _n in (3, 2, 1):
                                if not (visual_dir / f"quiz_d{_n}.png").exists():
                                    (visual_dir / f"quiz_d{_n}.png").write_bytes(quiz_digit_png(_n))
                            _fx.update({"digits": [f"visuals/quiz_d{_n}.png" for _n in (3, 2, 1)],
                                        "count": QUIZ_SECONDS})
                        entry["quiz_fx"] = _fx
                # Full-screen picture style: caption overlay + continuous zoom (slice set below).
                # (web series talking clips carry an overlay without kb: name + subtitle over the video)
                if isinstance(_sl, dict) and (_sl.get("kb") or _sl.get("overlay")):
                    if _sl.get("kb"):
                        entry["kb_key"] = s.visual_url
                    if _sl.get("overlay"):
                        _ov = f"{s.order:03d}_ov.png"
                        try:
                            _localize(storage, _sl["overlay"], visual_dir / _ov)
                            entry["overlay"] = f"visuals/{_ov}"
                        except Exception as _oe:
                            await _log(session, job, f"Scene {s.order}: caption overlay missing ({str(_oe)[:120]})")
                # Lessons: science animation / picture zoom beside the board.
                _pn = _sl.get("panel") if isinstance(_sl, dict) else None
                if isinstance(_pn, dict) and _pn.get("ref"):
                    try:
                        from app.services.lesson_anim import write_frames

                        _adir = f"anim/{s.order:03d}"
                        _pic = None
                        if _pn.get("kind") == "picture":
                            _pic = storage.read_bytes(_key_from_url(_pn["ref"]))
                        n_fr = await asyncio.to_thread(
                            write_frames, tmpdir / _adir, int(_pn["w"]), int(_pn["h"]), _pn.get("theme") or "colour",
                            _pn["ref"] if _pn.get("kind") == "anim" else None, _pic,
                        )
                        _done_panels += 1
                        if _done_panels % 3 == 0 or _done_panels == _n_panels:
                            job.progress = min(5, int(5 * _done_panels / max(1, _n_panels)))
                            await _log(session, job, f"Visual panels ready: {_done_panels}/{_n_panels}")
                        if n_fr:
                            entry["anim"] = {"dir": _adir, "x": int(_pn["x"]), "y": int(_pn["y"]),
                                             "key": f"{_pn.get('kind')}|{_pn['ref']}|{_pn.get('theme')}|{_pn['w']}x{_pn['h']}"}
                    except Exception as _ae:
                        await _log(session, job, f"Scene {s.order}: visual aid skipped ({str(_ae)[:160]})")
                # Sub-visuals: cut to a new image every few seconds within
                # this scene (weighted by narration chunk word counts).
                try:
                    subs = json.loads(s.sub_visuals) if getattr(s, "sub_visuals", None) else []
                except Exception:
                    subs = []
                if isinstance(subs, list) and len(subs) > 1:
                    visual_entries = []
                    ok = True
                    for j, sub in enumerate(subs):
                        url = sub.get("url") if isinstance(sub, dict) else None
                        if not url:
                            ok = False
                            break
                        s_ext = Path(_key_from_url(url)).suffix or v_ext
                        s_name = f"{s.order:03d}_s{j}{s_ext}"
                        _localize(storage, url, visual_dir / s_name)
                        visual_entries.append(
                            {
                                "path": f"visuals/{s_name}",
                                "weight": float(sub.get("words") or 1),
                            }
                        )
                    if ok and len(visual_entries) > 1:
                        entry["visuals"] = visual_entries
                entries.append(entry)
            # Full-screen pictures: scenes in a row on the same picture zoom as one move.
            if any(e.get("kb_key") for e in entries):
                from app.render.assemble import TAIL as _TAIL
                from app.services.picture_scenes import ken_burns_slices

                _groups = []
                for e in entries:
                    try:
                        _d = probe_duration(tmpdir / e["audio"]) + _TAIL
                    except (Exception, SystemExit):
                        _d = 4.0
                    _groups.append((e.get("kb_key"), _d))
                for e, sl in zip(entries, ken_burns_slices(_groups)):
                    e.pop("kb_key", None)
                    if sl:
                        e["kb"] = list(sl)
            if _paused:
                await _log(session, job, f"Step pauses: +{_paused:.0f}s of silence for students to read and copy "
                                         f"({(_plesson or {}).get('pause') or 'normal'})")
            (tmpdir / "scenes.json").write_text(
                json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8"
            )

            # Background music: per-video override -> channel default -> none.
            # assemble.py loops music.mp3 under the voice with sidechain ducking.
            channel = await session.get(Channel, video.channel_id)
            music_url = video.music_url or (channel.music_url if channel else None)
            if video.music_enabled is False:
                music_url = None
            music_volume = video.music_volume if video.music_volume is not None else 0.22
            if music_url:
                _localize(storage, music_url, tmpdir / "music.mp3")
                await _log(
                    session, job,
                    f"Music: {music_url} (volume {music_volume}) — looped + ducked",
                )
            # Script-aligned subtitles: exact narration, timed from the same
            # probed voice durations assemble.py uses for the scene timeline.
            srt_path = tmpdir / "subtitles.srt"
            burn_subs = opts.get("burn_subs") is True
            sub_font = font_for_language(video_language(video, channel.language if channel else None))
            try:
                _timed = []
                for s, e in zip(scenes, entries):
                    try:
                        _d = probe_duration(tmpdir / e["audio"])
                    except (Exception, SystemExit):
                        _d = float(s.audio_duration or 0.0)
                    _timed.append((s.narration or "", _d))
                srt_text = build_srt(_timed)
                if srt_text.strip():
                    srt_path.write_text(srt_text, encoding="utf-8")
                    if burn_subs:
                        (tmpdir / "subtitles.ass").write_text(
                            build_ass(_timed, sub_font), encoding="utf-8"
                        )
                    await _log(
                        session, job,
                        f"Subtitles: {srt_text.count(' --> ')} cues"
                        + (f" (burning in, font {sub_font})" if burn_subs else " (SRT only)"),
                    )
            except Exception as _se:
                burn_subs = False
                await _log(session, job, f"Subtitle build failed (non-fatal): {str(_se)[:200]}")
            watermark_text = (channel.watermark_text or "").strip() if channel else ""
            watermark_motion = bool(channel and channel.watermark_type == "motion")
            strip_pct = (channel.strip_watermark_pct or 0.0) if channel else 0.0
            ov_items = effective_items(video, channel)
            for _i, _it in enumerate(ov_items):
                if _it.get("kind") == "image" and _it.get("image_url"):
                    _dest = tmpdir / f"overlay_{_i}.png"
                    _localize(storage, _it["image_url"], _dest)
                    _it["image_path"] = str(_dest)
            ov_items = [
                it for it in ov_items
                if it.get("kind") != "image" or it.get("image_path")
            ]
            if ov_items:
                _total = sum(int(it.get("seconds") or 30) for it in ov_items)
                await _log(
                    session, job,
                    f"Overlay playlist: {len(ov_items)} ad(s), loop {_total}s "
                    f"({', '.join(it['kind'] for it in ov_items)})",
                )
            if strip_pct:
                await _log(session, job, f"Stripping bottom {strip_pct:.0%} from visuals (provider watermarks)")
            if watermark_text:
                await _log(
                    session, job,
                    f"Watermark: {watermark_text!r} ({'motion' if watermark_motion else 'static'})",
                )

            # Scene render cache: reuse finished segments from storage when
            # inputs are unchanged (resume after stop/timeout/deploy).
            _scene_keys: dict[int, str] = {}
            _reuse: dict[int, Path] = {}
            _cache_errors: list[str] = []
            _cache_dir = tmpdir / "cache"
            _cache_dir.mkdir(parents=True, exist_ok=True)
            for _i, _entry in enumerate(entries):
                _files = [tmpdir / _entry["audio"]]
                if _entry.get("overlay"):
                    _files.append(tmpdir / _entry["overlay"])
                if _entry.get("quiz_fx"):
                    _files.append(tmpdir / _entry["quiz_fx"]["card"])
                if _entry.get("visuals"):
                    _files += [tmpdir / _v["path"] for _v in _entry["visuals"]]
                else:
                    _files.append(tmpdir / _entry["visual"])
                _params = {
                    "v": 2,  # 2: bitrate-capped encodes (assemble.VCAP)
                    "motion": _entry.get("motion"),
                    "strip": strip_pct,
                    "crf": 21,
                    "weights": [_v.get("weight") for _v in _entry.get("visuals", [])],
                    "write": _entry.get("write"),
                    "teacher": _entry.get("teacher"),
                    **({"student": _entry["student"]} if _entry.get("student") else {}),
                    **({"kb": _entry["kb"]} if _entry.get("kb") else {}),
                    **({"quiz": _entry["quiz_fx"]} if _entry.get("quiz_fx") else {}),
                    "anim": (_entry.get("anim") or {}).get("key"),
                }
                try:
                    _ckey = _scene_cache_key(_files, _params)
                except Exception:
                    continue
                _scene_keys[_i] = _ckey
                if storage.exists(_ckey):
                    _dest = _cache_dir / f"scene_{_i:03d}.mp4"
                    try:
                        _localize(storage, f"/files/{_ckey}", _dest)
                        _reuse[_i] = _dest
                    except Exception:
                        pass
            if _reuse:
                await _log(session, job, f"Render cache: reusing {len(_reuse)}/{len(entries)} finished scene(s)")

            def _on_scene_rendered(_idx: int, _path, _dur) -> None:
                _ck = _scene_keys.get(_idx)
                if not _ck or _idx in _reuse:
                    return
                try:
                    with open(_path, "rb") as _fh:
                        storage.put_file(_ck, _fh, "video/mp4")
                except Exception as _e:
                    _cache_errors.append(str(_e)[:120])

            video.status = "rendering"
            await session.commit()
            await _log(session, job, f"Assembling {len(scenes)} scenes with FFmpeg…")

            # Assembly runs in a thread so a poller can persist progress %
            # (scenes are 0-90%, finishing/SHORT encode 95%, done 100%).
            _prog_state = {"done": 0, "total": len(scenes), "phase": 0}

            def _on_progress(done: int, total: int, scene_id=None, phase_pct=None) -> None:
                _prog_state["done"] = done
                if total:
                    _prog_state["total"] = total
                if phase_pct:
                    _prog_state["phase"] = max(_prog_state.get("phase", 0), int(phase_pct))

            async def _progress_poller() -> None:
                last_pct = -1
                while True:
                    await asyncio.sleep(2)
                    total = _prog_state["total"] or 1
                    pct = min(99, max(int(_prog_state["done"] / total * 90), int(_prog_state.get("phase", 0))))
                    if pct != last_pct:
                        last_pct = pct
                        async with AsyncSessionLocal() as _s:
                            _j = await _s.get(Job, job.id)
                            if _j is not None and _j.status == "running":
                                _j.progress = pct
                                await _s.commit()

            def _assemble_sync():
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    outs = assemble_project(
                        project_dir=str(tmpdir),
                        burn_subs=burn_subs and srt_path.exists(),
                        font=sub_font,
                        short_seconds=55,
                        crf=21,
                        music_volume=music_volume,
                        watermark_text=watermark_text,
                        watermark_motion=watermark_motion,
                        crop_bottom_pct=strip_pct,
                        overlay_items=ov_items,
                        on_progress=_on_progress,
                        reuse_scenes=_reuse,
                        on_scene_rendered=_on_scene_rendered,
                    )
                return outs, buf.getvalue()

            _poller = asyncio.create_task(_progress_poller())
            try:
                outputs, _stdout_text = await asyncio.to_thread(_assemble_sync)
            finally:
                _poller.cancel()
                try:
                    await _poller
                except asyncio.CancelledError:
                    pass
            tail = "\n".join(_stdout_text.splitlines()[-30:])
            if tail:
                await _log(session, job, f"ffmpeg output (tail):\n{tail}")
            if _cache_errors:
                await _log(session, job, f"Render cache store failed for {len(_cache_errors)} scene(s) (non-fatal): {_cache_errors[0]}")
            job.progress = 98
            await session.commit()

            with open(outputs["final"], "rb") as f:
                video.final_url = storage.put_file(
                    f"videos/{video.id}/final.mp4", f, "video/mp4"
                )
            if outputs.get("short"):
                with open(outputs["short"], "rb") as f:
                    video.short_url = storage.put_file(
                        f"videos/{video.id}/short.mp4", f, "video/mp4"
                    )
            if srt_path.exists():
                try:
                    with open(srt_path, "rb") as f:
                        video.subtitles_url = storage.put_file(
                            f"videos/{video.id}/subtitles.srt", f, "application/x-subrip"
                        )
                except Exception as _ue:
                    await _log(session, job, f"Subtitle upload failed (non-fatal): {str(_ue)[:200]}")

            # Clean masters: from this render's clean pass when ads were
            # burned in, otherwise the render itself is clean (flag only).
            if outputs.get("clean"):
                with open(outputs["clean"], "rb") as fh:
                    storage.put_file(f"videos/{video.id}/final_clean.mp4", fh, "video/mp4")
                _cs_dir = tmpdir / "cleanshort"
                _cs_dir.mkdir(parents=True, exist_ok=True)
                _cs = make_short(Path(outputs["clean"]), _cs_dir, 55, 21)
                with open(_cs, "rb") as fh:
                    storage.put_file(f"videos/{video.id}/short_clean.mp4", fh, "video/mp4")
                video.clean_master_ready = True
            else:
                for _ck in (f"videos/{video.id}/final_clean.mp4", f"videos/{video.id}/short_clean.mp4"):
                    try:
                        storage.delete(_ck)
                    except Exception:
                        pass
                video.clean_master_ready = True  # this render has no burned ads

            # Optional social shots (YouTube Shorts / FB / IG Reels): vertical
            # Part-01..N clips snapped to scene boundaries, from the clean
            # master when available. Failures here never fail the main render.
            if opts.get("social_shots"):
                try:
                    durations = [
                        (s.audio_duration
                         or (len((s.narration or "").split()) / 2.17 if s.narration else 4.0))
                        + 0.35  # renderer tail per scene
                        for s in scenes
                    ]
                    total_dur = sum(durations)
                    rec = recommended_shot_count(total_dur)
                    try:
                        requested = int(opts.get("shots_count") or 0)
                    except (TypeError, ValueError):
                        requested = 0
                    if requested <= 0:
                        requested = rec
                    min60 = math.ceil(total_dur / 60) if total_dur else 1
                    count = max(requested, min60)
                    count = min(count, len(scenes))
                    if count != requested:
                        await _log(
                            session, job,
                            f"Social shots: count adjusted {requested} -> {count} "
                            f"(recommended {rec}, min for <=60s parts {min60})",
                        )
                    ranges = plan_social_shots(durations, count)
                    cum = [0.0]
                    for d in durations:
                        cum.append(cum[-1] + d)
                    burn = opts.get("burn_part_label", True) is not False
                    src_path = Path(outputs.get("clean") or outputs["final"])
                    await _log(
                        session, job,
                        f"Social shots: making {len(ranges)} vertical part(s) from clean master"
                        if outputs.get("clean") else
                        f"Social shots: making {len(ranges)} vertical part(s)",
                    )
                    shots_dir = tmpdir / "social"
                    shots_dir.mkdir(parents=True, exist_ok=True)
                    manifest_parts = []
                    for pi, (s0, s1) in enumerate(ranges):
                        label = f"Part-{pi + 1:02d}"
                        start_s = cum[s0]
                        dur_s = cum[s1] - cum[s0]
                        out_p = shots_dir / f"part-{pi + 1:02d}.mp4"
                        if not _encode_social_part(src_path, start_s, dur_s, label.replace("-", " "), out_p, burn):
                            await _log(session, job, f"Social shots: {label} encode failed — skipped")
                            continue
                        key = f"social-shots/{video.id}/part-{pi + 1:02d}.mp4"
                        with open(out_p, "rb") as fh:
                            url = storage.put_file(key, fh, "video/mp4")
                        manifest_parts.append({
                            "index": pi + 1,
                            "label": label,
                            "key": key,
                            "url": url,
                            "duration": round(dur_s, 3),
                            "start": round(start_s, 3),
                            "size": out_p.stat().st_size,
                        })
                        job.progress = min(99, 98 + int((pi + 1) / max(1, len(ranges))))
                        await session.commit()
                    zip_url = None
                    if manifest_parts:
                        zip_path = shots_dir / "shots.zip"
                        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
                            for p in manifest_parts:
                                zf.write(shots_dir / f"part-{p['index']:02d}.mp4", arcname=f"{p['label']}.mp4")
                        with open(zip_path, "rb") as fh:
                            zip_url = storage.put_file(f"social-shots/{video.id}/shots.zip", fh, "application/zip")
                        video.social_shots = json.dumps({
                            "count": len(manifest_parts),
                            "duration": round(total_dur, 3),
                            "requested": requested,
                            "recommended": rec,
                            "zip_url": zip_url,
                            "parts": manifest_parts,
                        })
                        await _log(session, job, f"Social shots: {len(manifest_parts)} part(s) ready")
                    else:
                        video.social_shots = None
                except Exception as e:
                    await _log(session, job, f"Social shots failed (main video OK): {str(e)[:300]}")
                    video.social_shots = None
            else:
                video.social_shots = None

            # Auto-thumbnail: generate by default after render (only if the
            # user hasn't already generated/uploaded one — theirs wins).
            _lesson_thumb = None
            if not video.thumbnail_url and video.kind == "lesson" and video.lesson:
                try:
                    from app.services.lesson_slides import normalize_lesson as _nl
                    from app.services.lesson_thumb import lesson_thumbnail_for

                    _tl = _nl(video.lesson)
                    if _tl.get("format") == "story":
                        from app.services.series import story_thumbnail

                        _lesson_thumb = await story_thumbnail(session, video, storage)
                        _tmsg = "Episode thumbnail generated (series poster + characters)"
                    else:
                        _lesson_thumb = lesson_thumbnail_for(
                            _tl, video.topic or "", video.title or "", channel.name if channel else "",
                            channel=channel, storage=storage, seed=video.id or 0,
                        )
                        _tmsg = ("Facts thumbnail generated (your face + #1 fact picture)"
                                 if _tl.get("format") == "facts" else "Lesson thumbnail generated (exam style)")
                    if _lesson_thumb:
                        video.thumbnail_url = storage.put_bytes(
                            f"videos/{video.id}/thumbnail.jpg", _lesson_thumb, "image/jpeg"
                        )
                        await _log(session, job, _tmsg)
                except Exception as _te:
                    await _log(session, job, f"Lesson thumbnail failed (non-fatal): {str(_te)[:200]}")
            if not video.thumbnail_url:
                try:
                    await _log(session, job, "Generating default thumbnail…")
                    _tbase = await generate_base_image(
                        f"YouTube documentary thumbnail background, dramatic and eye-catching, "
                        f"no text, no letters: {video.title or video.topic or 'documentary'}"
                    )
                    _thumb = await compose_thumbnail(
                        _tbase, video.title or video.topic or ""
                    )
                    video.thumbnail_url = storage.put_bytes(
                        f"videos/{video.id}/thumbnail.jpg", _thumb, "image/jpeg"
                    )
                    await _log(session, job, "Default thumbnail generated")
                except Exception as _te:
                    await _log(session, job, f"Auto-thumbnail failed (non-fatal): {str(_te)[:200]}")

            if _plesson is not None:
                try:
                    _ld = json.loads(video.lesson or "{}") or {}
                    _ld["rendered_pause"] = _plesson.get("pause") or "normal"
                    video.lesson = json.dumps(_ld, ensure_ascii=False)
                except Exception:
                    pass
            video.status = "rendered"
            job.status = "done"
            job.progress = 100
            job.finished_at = datetime.now(timezone.utc)
            await _log(session, job, "Done — final.mp4 (+ short.mp4) uploaded")
            await session.commit()
        except SystemExit as e:
            # assemble() sys.exits on ffmpeg failure/timeout — catch it here so
            # the DB job gets a real failed/retry status instead of going stale.
            await _fail(session, job, video, f"Render aborted: {e}")
        except Exception as e:
            await _fail(session, job, video, str(e))
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)
