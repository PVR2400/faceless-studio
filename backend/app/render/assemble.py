#!/usr/bin/env python3
"""
assemble.py - turn a faceless-video project folder into a finished YouTube MP4.

Project folder layout
---------------------
my_video/
  scenes.json        list of scenes (see below)
  audio/001.wav      one voiceover file per scene (wav/mp3, any rate)
  visuals/001.png    one image OR video clip per scene
  music.mp3          optional background music (looped + ducked under the voice)
  subtitles.srt      optional; burned in when burn_subs=True

scenes.json
-----------
[
  {"id": 1, "visual": "visuals/001.png", "audio": "audio/001.wav", "motion": "zoom_in"},
  {"id": 2, "visual": "visuals/002.mp4", "audio": "audio/002.wav"},
  ...
]
  motion (images only, optional): zoom_in | zoom_out | pan_left | pan_right | static
  If omitted, motions rotate automatically so consecutive scenes differ.
  A video clip is trimmed (or looped) to the length of its scene's voiceover.

Output
------
my_video/out/final.mp4   1920x1080, 30 fps, H.264 + AAC, loudness -14 LUFS
my_video/out/short.mp4   optional 1080x1920 vertical cut (short_seconds > 0)

Usage (as module)
-----------------
from app.render.assemble import assemble

result = assemble(
    project_dir="/path/to/my_video",
    burn_subs=False,
    short_seconds=0,
    crf=21,
    music_volume=0.22,
    font="Noto Sans Telugu",
    keep_temp=False,
)
# result: {"final": "/path/to/my_video/out/final.mp4", "short": "/path/to/my_video/out/short.mp4"}

CLI (still works)
-----------------
python -m app.render.assemble my_video
python -m app.render.assemble my_video --burn-subs --font "Noto Sans Telugu" --short 55
python -m app.render.assemble my_video --music-volume 0.18 --crf 20

Needs ffmpeg + ffprobe on PATH. Windows works too (use `py -m app.render.assemble ...`).
"""
import argparse
import json
from concurrent.futures import ThreadPoolExecutor
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional

from app.render.teacher import concat_list as teacher_concat_list
from app.render.teacher import normalize_variant as normalize_teacher
from app.render.teacher import position as teacher_pos
from app.render.teacher import normalize_student
from app.render.teacher import student_position

W, H, FPS = 1920, 1080, 30
TAIL = 0.35  # seconds of breathing room after each scene's narration
# Bitrate ceiling for every x264 encode. ultrafast + CRF alone is tiny for still
# pictures but ~15 Mbps for real motion (web-series talking clips: a 3.5-min
# episode came out at 406 MB and would not stream). Capped CRF keeps stills
# small and motion at ~5 Mbps (YouTube re-encodes uploads anyway).
VCAP = ["-maxrate", "5M", "-bufsize", "10M"]
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".gif"}
MOTIONS = ["zoom_in", "pan_right", "zoom_out", "pan_left"]


def run(cmd: list, timeout: int = 1800) -> str:
    """Run a command with a hard timeout and detached stdin.

    Without this, a stalled ffmpeg (e.g. waiting on stdin or on frames that
    never arrive for an xfade) blocks the render job forever — observed in
    production as a >1h 'running' job with no log progress.
    """
    print("  $", " ".join(str(c) for c in cmd[:6]), "...", flush=True)
    try:
        r = subprocess.run(
            [str(c) for c in cmd],
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        sys.exit(f"\nffmpeg TIMED OUT after {timeout}s: {' '.join(str(c) for c in cmd[:8])} ...")
    if r.returncode != 0:
        sys.exit(f"\nffmpeg failed:\n{r.stderr[-2500:]}")
    return r.stdout


def duration(path: Path) -> float:
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
               "-of", "default=nw=1:nk=1", str(path)])
    return float(out.strip())


def _strip_segment(crop_bottom_pct: float) -> str:
    """Filter segment removing a bottom watermark band, then rescaling to 1080p."""
    p = max(0.0, min(float(crop_bottom_pct or 0.0), 0.4))
    if p <= 0:
        return ""
    return f",crop=iw:ih*{1.0 - p:.3f}:0:0,scale={W}:{H}"


def motion_filter(motion: str, frames: int, crop_bottom_pct: float = 0.0) -> str:
    """Ken Burns move on a still image.

    Performance note: the pre-chain runs ONCE on the single source frame, so
    the watermark strip lives there (not after zoompan). zoompan then works
    at output resolution — the previous 2x supersampling (3840x2160) plus a
    per-frame strip rescale made renders ~10x slower on throttled CPUs.
    """
    z_step = 0.15 / frames  # total 15% zoom over the scene
    p = max(0.0, min(float(crop_bottom_pct or 0.0), 0.4))
    pre = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}"
    if p > 0:
        pre += f",crop={W}:{int(H * (1.0 - p))}:0:0"
    pre += ","
    if motion == "static":
        # Board/lesson slides: no camera move — text must stay put and sharp.
        zp = "zoompan=z=1:x=0:y=0"
    elif motion == "zoom_in":
        zp = f"zoompan=z='1+{z_step}*on':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2'"
    elif motion == "zoom_out":
        zp = f"zoompan=z='1.15-{z_step}*on':x='iw/2-iw/zoom/2'"
    elif motion == "pan_right":
        zp = f"zoompan=z='1.12':x='(iw-iw/zoom)*on/{frames}':y='ih/2-ih/zoom/2'"
    else:  # pan_left
        zp = f"zoompan=z='1.12':x='(iw-iw/zoom)*(1-on/{frames})':y='ih/2-ih/zoom/2'"
    return pre + zp + f":d={frames}:s={W}x{H}:fps={FPS},format=yuv420p"


def _concat_files(files: list, out: Path) -> Path:
    listfile = out.parent / (out.stem + "_list.txt")
    listfile.write_text("".join(f"file '{p.as_posix()}'\n" for p in files), encoding="utf-8")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listfile), "-c", "copy", str(out)])
    return out


def _render_visual_clip(visual: Path, seconds: float, motion: str, out: Path, crf: int, crop_bottom_pct: float = 0.0):
    """Render one visual (still Ken Burns or looping clip) to a video-only segment.

    Intermediate encode (the finish() pass re-encodes at veryfast), so use
    ultrafast here — several times faster on throttled CPUs.
    """
    frames = max(1, int(round(seconds * FPS)))
    enc = ["-c:v", "libx264", "-preset", "ultrafast", *VCAP, "-crf", str(crf), "-r", str(FPS)]
    if visual.suffix.lower() in VIDEO_EXT:
        p = max(0.0, min(float(crop_bottom_pct or 0.0), 0.4))
        strip = f",crop=iw:ih*{1.0 - p:.3f}:0:0" if p > 0 else ""
        # Single resample: crop source to the 16:9 region (then optional strip
        # crop, which is free), scale once to 1080p.
        vf = (f"crop='min(iw,ih*{W}/{H})':'min(ih,iw*{H}/{W})':(iw-ow)/2:(ih-oh)/2"
              f"{strip},scale={W}:{H},fps={FPS},format=yuv420p")
        cmd = ["ffmpeg", "-y", "-stream_loop", "-1", "-i", str(visual),
               "-vf", vf, "-t", f"{seconds:.3f}", *enc, str(out)]
    else:
        vf = motion_filter(motion, frames, crop_bottom_pct)
        cmd = ["ffmpeg", "-y", "-i", str(visual),
               "-vf", vf, "-t", f"{seconds:.3f}", *enc, str(out)]
    run(cmd)
    return out


XFADE = 0.4  # seconds of crossfade overlap between sub-visuals in one scene

PEN_PNG = Path(__file__).resolve().parent.parent / "assets" / "pen.png"
PEN_TIP = (10, 190)  # felt-tip pixel inside pen.png


def write_timeline(boxes: list, dur: float) -> list[tuple[float, float]]:
    """(start, end) per ink box: writing speed ~1100 px/s, 0.8–3.2 s total,
    never more than ~65% of the narration so the finished line is read."""
    widths = [max(1.0, float(b[2])) for b in boxes]
    total = sum(widths)
    t_all = min(max(0.8, total / 1100.0), 3.2, max(0.5, dur * 0.65))
    out, t = [], 0.0
    for w in widths:
        d = t_all * w / total
        out.append((t, t + d))
        t += d
    return out


def write_filter(boxes: list, dur: float, bg: str, pen: bool, teacher_in: int | None = None,
                 anim_in: int | None = None, anim_xy: tuple[int, int] = (0, 0),
                 student_in: int | None = None) -> str:
    """filter_complex animating handwriting on a still board: each ink box
    is hidden by a board-coloured cover that slides right (revealing the
    ink left-to-right), and a marker pen follows the reveal edge.
    Inputs: [0:v] board image (looped), [2:v] pen sprite (looped),
    [teacher_in:v] talking-teacher sprite sequence (concat list), if any."""
    times = write_timeline(boxes, dur)
    fc = [f"[0:v]scale={W}:{H},setsar=1,fps={FPS},format=rgb24[b0]"]
    for i, (box, (s0, s1)) in enumerate(zip(boxes, times)):
        x, y, w, h = box[:4]
        cbg = box[4] if len(box) > 4 and box[4] else bg  # exact board colour sampled at slide render
        span = max(0.001, s1 - s0)
        fc.append(f"color=c=0x{cbg}:s={int(w)}x{int(h)}:r={FPS}:d={dur:.3f},format=rgb24[c{i}]")
        fc.append(
            f"[b{i}][c{i}]overlay=x='{int(x)}+{int(w)}*clip((t-{s0:.3f})/{span:.3f},0,1)':y={int(y)}"
            f":eval=frame:enable='lt(t,{s1:.3f})'[b{i + 1}]"
        )
    last = f"b{len(boxes)}"
    if anim_in is not None:
        # Visual-aid panel: the animation plays once, then its last frame holds.
        fc.append(f"[{anim_in}:v]fps={FPS},format=rgba[anm]")
        fc.append(f"[{last}][anm]overlay=x={int(anim_xy[0])}:y={int(anim_xy[1])}:eof_action=repeat[ba]")
        last = "ba"
    if pen and boxes:
        xs, ys = [], []
        for box, (s0, s1) in zip(boxes, times):
            x, y, w, h = box[:4]
            span = max(0.001, s1 - s0)
            on = f"gte(t,{s0:.3f})*lt(t,{s1:.3f})"
            xs.append(f"{on}*({int(x)}+{int(w)}*(t-{s0:.3f})/{span:.3f})")
            ys.append(f"{on}*({int(y)}+{int(h)}*(0.5+0.18*sin(t*29)))")
        end = times[-1][1]
        fc.append(
            f"[{last}][2:v]overlay=x='{'+'.join(xs)}-{PEN_TIP[0]}':y='{'+'.join(ys)}-{PEN_TIP[1]}'"
            f":eval=frame:enable='lt(t,{end:.3f})'[bp]"
        )
        last = "bp"
    if teacher_in is not None:
        tx, ty = teacher_pos(W, H)
        # Gentle idle sway so the teacher never looks frozen.
        fc.append(f"[{teacher_in}:v]fps={FPS},format=rgba[tch]")
        fc.append(f"[{last}][tch]overlay=x='{tx}+4*sin(t*1.3)':y='{ty}+3*sin(t*1.9)':eval=frame:shortest=0[bt]")
        last = "bt"
    if student_in is not None:
        sx, sy = student_position(W, H)
        # A lively little bob while the student talks.
        fc.append(f"[{student_in}:v]fps={FPS},format=rgba[stu]")
        fc.append(f"[{last}][stu]overlay=x='{sx}+3*sin(t*2.1)':y='{sy}+4*abs(sin(t*2.6))':eval=frame:shortest=0[bs]")
        last = "bs"
    fc.append(f"[{last}]format=yuv420p[vout]")
    return ";".join(fc)


def host_clip_filter() -> str:
    """The creator's recorded clip at 16:9: fitted (never cropped — a phone
    video keeps the face) over a blurred, zoomed copy of itself; its own
    sound levelled, then held/padded for TAIL like a voiced scene."""
    return (
        f"[0:v]setsar=1,split[hb][hf];"
        f"[hb]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=24:2,eq=brightness=-0.08[bg];"
        f"[hf]scale={W}:{H}:force_original_aspect_ratio=decrease[fg];"
        f"[bg][fg]overlay=(W-w)/2:(H-h)/2,fps={FPS},tpad=stop_mode=clone:stop_duration={TAIL},format=yuv420p[vout];"
        f"[0:a]aresample=48000,loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000,apad=pad_dur={TAIL}[aout]"
    )


def render_host_clip(clip: Path, idx: int, tmp: Path, crf: int):
    dur = duration(clip) + TAIL
    out = tmp / f"scene_{idx:03d}.mp4"
    run(["ffmpeg", "-y", "-i", str(clip), "-filter_complex", host_clip_filter(),
         "-map", "[vout]", "-map", "[aout]", "-t", f"{dur:.3f}",
         "-c:v", "libx264", "-preset", "ultrafast", *VCAP, "-crf", str(crf), "-r", str(FPS),
         "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", str(out)])
    return out, dur


def render_scene(proj: Path, scene: dict, idx: int, tmp: Path, crf: int, crop_bottom_pct: float = 0.0):
    if scene.get("motion") == "host":
        # The creator's own recorded clip: its picture AND its sound.
        clip = proj / scene["visual"]
        if not clip.exists():
            sys.exit(f"Missing clip for scene {scene.get('id', idx)}: {clip}")
        return render_host_clip(clip, idx, tmp, crf)
    audio = proj / scene["audio"]
    if not audio.exists():
        sys.exit(f"Missing file for scene {scene.get('id', idx)}: {audio}")
    dur = duration(audio) + TAIL
    out = tmp / f"scene_{idx:03d}.mp4"
    # Scene files are intermediates (finish() re-encodes the final at veryfast),
    # so ultrafast here is a large speed win on throttled CPUs.
    enc = ["-c:v", "libx264", "-preset", "ultrafast", *VCAP, "-crf", str(crf), "-r", str(FPS),
           "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2"]
    afilter = ["-af", f"apad=pad_dur={TAIL}"]

    visuals = scene.get("visuals") or []
    if visuals:
        # Multi-visual scene: cut to a new image every few seconds (weighted
        # by narration chunk), crossfaded, instead of holding one still.
        n = len(visuals)
        weights = [float(v.get("seconds") or v.get("weight") or 1) for v in visuals]
        total_w = sum(weights) or 1.0
        input_total = dur + (n - 1) * XFADE  # xfades overlap, add back
        secs = [input_total * w / total_w for w in weights]
        jobs = []
        for j, v in enumerate(visuals):
            vpath = proj / v["path"]
            if not vpath.exists():
                sys.exit(f"Missing file for scene {scene.get('id', idx)} sub {j}: {vpath}")
            motion = v.get("motion") or MOTIONS[(idx + j) % len(MOTIONS)]
            clip = tmp / f"scene_{idx:03d}_sub{j}.mp4"
            jobs.append((j, vpath, motion, clip))

        def _one(job):
            j, vpath, motion, clip = job
            _render_visual_clip(vpath, secs[j], motion, clip, crf, crop_bottom_pct)
            return j, clip

        # Two subclip encodes in parallel (subprocesses release the GIL);
        # helps when the CPU quota has any burst parallelism at all.
        with ThreadPoolExecutor(max_workers=2) as _ex:
            rendered = sorted(_ex.map(_one, jobs))
        clips = []
        for j, clip in rendered:
            actual = duration(clip)
            if actual < secs[j] * 0.85:
                sys.exit(
                    f"subclip too short for scene {scene.get('id', idx)} sub {j}: "
                    f"got {actual:.2f}s, expected ~{secs[j]:.2f}s ({visuals[j].get('path')})"
                )
            clips.append(clip)
        if n == 1:
            joined = clips[0]
            cmd = ["ffmpeg", "-y", "-i", str(joined), "-i", str(audio),
                   "-map", "0:v:0", "-map", "1:a:0", *afilter,
                   "-t", f"{dur:.3f}", *enc, str(out)]
        else:
            # Normalize every input to the same timebase/framerate first:
            # xfade stalls forever when input timebases disagree.
            fc = [f"[{j}:v]settb=AVTB,fps={FPS}[n{j}]" for j in range(n)]
            offset = 0.0
            prev = "n0"
            for j in range(1, n):
                offset += secs[j - 1] - XFADE
                label = f"v{j}" if j < n - 1 else "vout"
                fc.append(f"[{prev}][n{j}]xfade=transition=fade:duration={XFADE}:offset={offset:.3f}[{label}]")
                prev = label
            inputs: list[str] = []
            for c in clips:
                inputs += ["-i", str(c)]
            cmd = ["ffmpeg", "-y", *inputs, "-i", str(audio),
                   "-filter_complex", ";".join(fc),
                   "-map", "[vout]", "-map", f"{n}:a:0", *afilter,
                   "-t", f"{dur:.3f}", *enc, str(out)]
        run(cmd)
        return out, dur

    visual = proj / scene["visual"]
    if not visual.exists():
        sys.exit(f"Missing file for scene {scene.get('id', idx)}: {visual}")
    frames = int(round(dur * FPS))

    kb = scene.get("kb")
    if kb and visual.suffix.lower() not in VIDEO_EXT and not scene.get("anim"):
        # Full-screen picture style: one continuous zoom across the scenes that
        # share this picture (z0 -> z1 is this scene's slice), captions on top.
        z0, z1 = float(kb[0]), float(kb[1])
        n = max(1, frames)
        # Zoom from a 1.33x source: smoother sub-pixel steps than zooming at 1080p.
        pre = "scale=2560:1440:force_original_aspect_ratio=increase,crop=2560:1440,setsar=1"
        zp = (f"zoompan=z='{z0}+({z1 - z0:.5f})*on/{n}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2'"
              f":d={n}:s={W}x{H}:fps={FPS}")
        inputs = ["-i", str(visual), "-i", str(audio)]
        ov = proj / scene["overlay"] if scene.get("overlay") else None
        if ov is not None and ov.exists():
            inputs += ["-loop", "1", "-framerate", str(FPS), "-t", f"{dur:.3f}", "-i", str(ov)]
            fc = f"[0:v]{pre},{zp},format=yuv420p[bg];[2:v]format=rgba[ov];[bg][ov]overlay=0:0,format=yuv420p[vout]"
        else:
            fc = f"[0:v]{pre},{zp},format=yuv420p[vout]"
        run(["ffmpeg", "-y", *inputs, "-filter_complex", fc,
             "-map", "[vout]", "-map", "1:a:0", *afilter,
             "-t", f"{dur:.3f}", *enc, str(out)])
        return out, dur

    teacher = normalize_teacher(scene.get("teacher"))
    student = normalize_student(scene.get("student"))
    if (scene.get("write") or teacher or student or scene.get("anim")) and visual.suffix.lower() not in VIDEO_EXT:
        # Lesson board: the new item is handwritten while the voice speaks
        # (whiteboard) and/or the animated teacher talks in the corner — or,
        # on a student line, the student talks while the teacher listens.
        boxes = scene.get("write") or []
        pen = PEN_PNG.exists() and bool(boxes)
        inputs = ["-loop", "1", "-framerate", str(FPS), "-t", f"{dur:.3f}", "-i", str(visual), "-i", str(audio)]
        n_in = 2
        if pen:
            inputs += ["-loop", "1", "-framerate", str(FPS), "-t", f"{dur:.3f}", "-i", str(PEN_PNG)]
            n_in += 1
        t_in = None
        if teacher:
            tlist = teacher_concat_list(teacher, audio, dur, FPS, tmp / f"teacher_{idx:03d}.txt", seed=idx,
                                        silent=bool(student))
            t_in = n_in
            inputs += ["-f", "concat", "-safe", "0", "-i", str(tlist)]
            n_in += 1
        a_in, a_xy = None, (0, 0)
        anim = scene.get("anim")
        if anim and (proj / anim["dir"]).is_dir():
            a_in = n_in
            inputs += ["-framerate", str(FPS), "-i", str(proj / anim["dir"] / "%04d.png")]
            a_xy = (int(anim.get("x", 0)), int(anim.get("y", 0)))
            n_in += 1
        s_in = None
        if student:
            slist = teacher_concat_list(student, audio, dur, FPS, tmp / f"student_{idx:03d}.txt", seed=idx + 7)
            s_in = n_in
            inputs += ["-f", "concat", "-safe", "0", "-i", str(slist)]
            n_in += 1
        fc = write_filter(boxes, dur, scene.get("write_bg") or "FBFBF8", pen, t_in, a_in, a_xy, s_in)
        run(["ffmpeg", "-y", *inputs, "-filter_complex", fc,
             "-map", "[vout]", "-map", "1:a:0", *afilter,
             "-t", f"{dur:.3f}", *enc, str(out)])
        return out, dur

    if visual.suffix.lower() in VIDEO_EXT:
        _p = max(0.0, min(float(crop_bottom_pct or 0.0), 0.4))
        _strip = f",crop=iw:ih*{1.0 - _p:.3f}:0:0" if _p > 0 else ""
        vf = (f"crop='min(iw,ih*{W}/{H})':'min(ih,iw*{H}/{W})':(iw-ow)/2:(ih-oh)/2"
              f"{_strip},scale={W}:{H},fps={FPS},format=yuv420p")
        ov = proj / scene["overlay"] if scene.get("overlay") else None
        if ov is not None and ov.exists():
            # Web series talking clip: the speaker's name + subtitle over the video.
            cmd = ["ffmpeg", "-y", "-stream_loop", "-1", "-i", str(visual), "-i", str(audio),
                   "-loop", "1", "-framerate", str(FPS), "-t", f"{dur:.3f}", "-i", str(ov),
                   "-filter_complex", f"[0:v]{vf}[bg];[2:v]format=rgba[ov];[bg][ov]overlay=0:0,format=yuv420p[vout]",
                   "-map", "[vout]", "-map", "1:a:0", *afilter, "-t", f"{dur:.3f}", *enc, str(out)]
        else:
            cmd = ["ffmpeg", "-y", "-stream_loop", "-1", "-i", str(visual), "-i", str(audio),
                   "-map", "0:v:0", "-map", "1:a:0", "-vf", vf, *afilter,
                   "-t", f"{dur:.3f}", *enc, str(out)]
    else:
        motion = scene.get("motion") or MOTIONS[idx % len(MOTIONS)]
        cmd = ["ffmpeg", "-y", "-i", str(visual), "-i", str(audio),
               "-map", "0:v:0", "-map", "1:a:0",
               "-vf", motion_filter(motion, frames, crop_bottom_pct), *afilter,
               "-t", f"{dur:.3f}", *enc, str(out)]
    run(cmd)
    return out, dur


def apply_quiz(proj: Path, fx: dict, scene_file: Path, dur: float, idx: int, tmp: Path, crf: int) -> Path:
    """Facts quiz: question card over the whole scene with a 3-2-1 countdown in
    its silent end, or (reveal) the answer card over the first seconds."""
    from app.services.quiz import REVEAL_SECONDS, quiz_windows

    card = proj / fx["card"]
    if not card.exists():
        return scene_file
    out = tmp / f"scene_{idx:03d}_quiz.mp4"
    inputs = ["-i", str(scene_file), "-loop", "1", "-framerate", str(FPS), "-t", f"{dur:.3f}", "-i", str(card)]
    if fx.get("reveal"):
        fc = [f"[0:v][1:v]overlay=0:0:enable='lt(t,{min(dur, REVEAL_SECONDS):.3f})'[vout]"]
    else:
        fc = ["[0:v][1:v]overlay=0:0[q0]"]
        last = "q0"
        digits = [proj / p for p in fx.get("digits") or []]
        wins = quiz_windows(dur, float(fx.get("count") or 3.0), TAIL)
        n_in = 2
        for k, (dp, (a, b)) in enumerate(zip(digits, wins)):
            if not dp.exists():
                continue
            inputs += ["-loop", "1", "-framerate", str(FPS), "-t", f"{dur:.3f}", "-i", str(dp)]
            fc.append(f"[{last}][{n_in}:v]overlay=0:0:enable='between(t,{a:.3f},{b:.3f})'[q{k + 1}]")
            last = f"q{k + 1}"
            n_in += 1
        fc.append(f"[{last}]null[vout]")
    run(["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(fc), "-map", "[vout]", "-map", "0:a:0",
         "-c:v", "libx264", "-preset", "ultrafast", *VCAP, "-crf", str(crf), "-r", str(FPS), "-pix_fmt", "yuv420p",
         "-c:a", "copy", "-t", f"{dur:.3f}", str(out)])
    return out


def concat(scene_files: list, tmp: Path) -> Path:
    listfile = tmp / "list.txt"
    listfile.write_text("".join(f"file '{p.as_posix()}'\n" for p in scene_files), encoding="utf-8")
    out = tmp / "joined.mp4"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listfile), "-c", "copy", str(out)])
    return out


_WATERMARK_FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]


def _escape_drawtext(text: str) -> str:
    out = []
    for ch in text.replace("\n", " ").strip():
        if ch in ("\\", ":", "'", "%", "[", "]"):
            out.append("\\" + ch)
        else:
            out.append(ch)
    return "".join(out)


def build_watermark_filter(text: str, motion: bool = False) -> str:
    """White bold watermark, top-right corner by default (clear of the player
    controls and Shorts UI at the bottom); motion drifts it across the top."""
    font_part = ""
    for cand in _WATERMARK_FONT_CANDIDATES:
        if Path(cand).exists():
            font_part = f"fontfile={cand}:"
            break
    x_expr = (
        "(w-tw-24)*(0.5+0.5*sin(2*PI*t/12))" if motion else "w-tw-24"
    )
    return (
        f"drawtext={font_part}text='{_escape_drawtext(text)}':fontsize=36:"
        f"fontcolor=white:borderw=2:bordercolor=black@0.6:"
        f"shadowcolor=black@0.6:shadowx=2:shadowy=2:alpha=0.92:"
        f"x='{x_expr}':y='24'"
    )


def build_ticker_filter(text: str, position: str = "bottom") -> str:
    """Scrolling ad/promo ticker (right-to-left, wraps). Bottom sits 64px up
    to clear the YouTube player controls; top pins to 24px."""
    font_part = ""
    for cand in _WATERMARK_FONT_CANDIDATES:
        if Path(cand).exists():
            font_part = f"fontfile={cand}:"
            break
    return (
        f"drawtext={font_part}text='{_escape_drawtext(text)}':fontsize=34:"
        f"fontcolor=white:box=1:boxcolor=black@0.55:boxborderw=12:alpha=0.95:"
        f"x='w-mod(t*150,w+tw)':y='{'24' if position == 'top' else 'h-th-64'}'"
    )


def build_static_text_filter(text: str, position: str = "bottom") -> str:
    """Fixed promo text, bottom-center in a translucent box."""
    font_part = ""
    for cand in _WATERMARK_FONT_CANDIDATES:
        if Path(cand).exists():
            font_part = f"fontfile={cand}:"
            break
    return (
        f"drawtext={font_part}text='{_escape_drawtext(text)}':fontsize=40:"
        f"fontcolor=white:box=1:boxcolor=black@0.55:boxborderw=12:alpha=0.95:"
        f"x=(w-tw)/2:y='{'24' if position == 'top' else 'h-th-64'}'"
    )


def build_scorebug_filter(text: str, position: str = "top-left") -> str:
    """Compact cricket-score style bug: small bold text in a padded dark box at a corner."""
    font_part = ""
    for cand in _WATERMARK_FONT_CANDIDATES:
        if Path(cand).exists():
            font_part = f"fontfile={cand}:"
            break
    pos = (position or "top-left").strip().lower()
    x_expr = "24" if pos.endswith("left") else "w-tw-24"
    y_expr = "24" if pos.startswith("top") else "h-th-24"
    return (
        f"drawtext={font_part}text='{_escape_drawtext(text)}':fontsize=30:"
        f"fontcolor=white:box=1:boxcolor=black@0.65:boxborderw=10:alpha=0.95:"
        f"x='{x_expr}':y='{y_expr}'"
    )


# ---------------------------------------------------------------------------
# Indic text overlays.
#
# drawtext in the production (Debian) ffmpeg has no complex-script shaping, so
# Telugu/Hindi/Tamil vowel signs and conjuncts come out broken. Text that
# needs shaping is instead rendered ONCE to a transparent PNG with libass
# (shaping=complex) and laid over the video with the overlay filter, using the
# same positions/motion/enable windows as the drawtext versions.
# ---------------------------------------------------------------------------

def needs_shaping(text: str) -> bool:
    """True for Indic scripts (Devanagari..Sinhala) that drawtext can't shape."""
    return any(0x0900 <= ord(ch) <= 0x0DFF for ch in text or "")


def _script_font(text: str) -> str:
    for ch in text:
        cp = ord(ch)
        if 0x0C00 <= cp <= 0x0C7F:
            return "Noto Sans Telugu"
        if 0x0900 <= cp <= 0x097F:
            return "Noto Sans Devanagari"
        if 0x0B80 <= cp <= 0x0BFF:
            return "Noto Sans Tamil"
        if 0x0C80 <= cp <= 0x0CFF:
            return "Noto Sans Kannada"
        if 0x0D00 <= cp <= 0x0D7F:
            return "Noto Sans Malayalam"
        if 0x0980 <= cp <= 0x09FF:
            return "Noto Sans Bengali"
    return "Noto Sans"


# drawtext em-size -> libass size: libass sizes by line height, which for Noto
# (and especially the tall Indic faces) is ~1.4x the em-size.
_LIBASS_SCALE = 1.4

# kind -> (drawtext size, text opacity, box?, outline/box opacity, outline px, shadow px)
_TEXT_STYLES = {
    "watermark": (36, 0.92, False, 0.6, 2, 2),
    "ticker": (34, 0.95, True, 0.55, 12, 0),
    "static": (40, 0.95, True, 0.55, 12, 0),
    "scorebug": (30, 0.95, True, 0.65, 10, 0),
}


def _ass_colour(bgr: str, opacity: float) -> str:
    alpha = round(255 * (1.0 - max(0.0, min(opacity, 1.0))))
    return f"&H{alpha:02X}{bgr}"


def _sprite_ass(text: str, kind: str, cw: int, ch: int, pad: int, mask: bool) -> str:
    size, t_op, box, o_op, outline, shadow = _TEXT_STYLES[kind]
    # The mask pass draws everything white (alpha kept) -> becomes the alpha plane.
    fg = "FFFFFF"
    edge = "FFFFFF" if mask else "000000"
    primary = _ass_colour(fg, t_op)
    edge_c = _ass_colour(edge, o_op * t_op)
    if box:
        # BorderStyle 4 (libass): ONE background box for the whole line in
        # BackColour, padded by Outline. (Style 3 boxes each glyph, leaving
        # notches under stacked Indic conjuncts.) Glyph outline made invisible.
        outline_c, back_c, border_style = "&HFF000000", edge_c, 4
    else:
        outline_c, back_c, border_style = edge_c, edge_c, 1
    style = (
        f"Style: S,{_script_font(text)},{round(size * _LIBASS_SCALE)},{primary},{primary},"
        f"{outline_c},{back_c},-1,0,0,0,100,100,0,0,{border_style},{outline},{shadow},"
        "7,0,0,0,1"
    )
    safe = text.replace("\n", " ").strip().replace("\\", "/").replace("{", "(").replace("}", ")")
    return "\n".join([
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {cw}", f"PlayResY: {ch}",
        "WrapStyle: 2", "ScaledBorderAndShadow: yes", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        style, "", "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        f"Dialogue: 0,0:00:00.00,0:00:05.00,S,,0,0,0,,{{\\pos({pad},{pad})}}{safe}", "",
    ])


def _filter_path(p: Path) -> str:
    return p.as_posix().replace(":", "\\:")


def render_text_sprite(text: str, kind: str, out_png: Path) -> tuple[int, int]:
    """Render shaped text (with its outline/box) to a tightly cropped RGBA PNG.

    Two libass passes on black: a colour pass and an all-white mask pass whose
    brightness becomes the alpha plane (works on any ffmpeg with libass,
    independent of how the ass filter treats RGBA). Returns (width, height).
    """
    size = _TEXT_STYLES[kind][0] * _LIBASS_SCALE
    pad = int(size) + 24
    cw = min(16000, max(640, int(len(text) * size * 0.9) + 2 * pad))
    cw += cw % 2
    ch = int(size * 2.2) + 2 * pad
    ch += ch % 2
    out_png.parent.mkdir(parents=True, exist_ok=True)
    col_ass = out_png.with_suffix(".c.ass")
    mask_ass = out_png.with_suffix(".m.ass")
    full = out_png.with_suffix(".full.png")
    col_ass.write_text(_sprite_ass(text, kind, cw, ch, pad, mask=False), encoding="utf-8")
    mask_ass.write_text(_sprite_ass(text, kind, cw, ch, pad, mask=True), encoding="utf-8")
    src = f"color=c=black:s={cw}x{ch}:d=1,format=gbrp"
    fg = (
        f"{src},ass='{_filter_path(col_ass)}':shaping=complex[c];"
        f"{src},ass='{_filter_path(mask_ass)}':shaping=complex,"
        f"extractplanes=r,split[m1][m2];"
        f"[c][m1]alphamerge,format=rgba[o]"
    )
    r = subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-filter_complex", fg,
         "-map", "[o]", "-frames:v", "1", str(full),
         "-map", "[m2]", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
        capture_output=True, stdin=subprocess.DEVNULL, timeout=120,
    )
    mask = r.stdout
    if r.returncode != 0 or len(mask) < cw * ch:
        raise RuntimeError(
            f"text sprite render failed: {r.stderr.decode('utf-8', 'replace')[-600:]}"
        )
    # Tight bounding box of everything visibly drawn (alpha > 8).
    squash = bytes(0 if v <= 8 else 255 for v in range(256))
    x0, x1, y0, y1 = cw, -1, ch, -1
    for y in range(ch):
        row = mask[y * cw:(y + 1) * cw].translate(squash)
        stripped = row.lstrip(b"\x00")
        if not stripped:
            continue
        y0 = min(y0, y)
        y1 = y
        x0 = min(x0, cw - len(stripped))
        x1 = max(x1, len(row.rstrip(b"\x00")) - 1)
    if x1 < 0:
        raise RuntimeError("text sprite rendered empty (font missing?)")
    w, h = x1 - x0 + 1, y1 - y0 + 1
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(full),
         "-vf", f"crop={w}:{h}:{x0}:{y0}", "-frames:v", "1", str(out_png)])
    for p in (col_ass, mask_ass, full):
        p.unlink(missing_ok=True)
    return w, h


def text_layer(kind: str, text: str, position: str, sprite_dir: Path, tag: str,
               motion: bool = False) -> tuple[list[str], str]:
    """(prelude filters, filter) for one text overlay.

    Usage: filters += prelude; filters.append(f"[{cur}]{filter}:{enable}[{nxt}]").
    Latin text keeps drawtext (prelude empty); Indic text becomes a shaped PNG
    sprite loaded with movie= and placed by overlay with equivalent expressions.
    """
    if not needs_shaping(text):
        if kind == "watermark":
            return [], build_watermark_filter(text, motion)
        if kind == "ticker":
            return [], build_ticker_filter(text, position)
        if kind == "scorebug":
            return [], build_scorebug_filter(text, position)
        return [], build_static_text_filter(text, position)

    png = Path(sprite_dir) / f"text_{tag}.png"
    render_text_sprite(text, kind, png)
    top = str(position or "").strip().lower().startswith("top")
    if kind == "watermark":
        x = "(W-w-24)*(0.5+0.5*sin(2*PI*t/12))" if motion else "W-w-24"
        y = "24"
    elif kind == "ticker":
        x, y = "W-mod(t*150,W+w)", "24" if top else "H-h-64"
    elif kind == "scorebug":
        pos = (position or "top-left").strip().lower()
        x = "24" if pos.endswith("left") else "W-w-24"
        y = "24" if pos.startswith("top") else "H-h-24"
    else:
        x, y = "(W-w)/2", "24" if top else "H-h-64"
    label = f"tx_{tag}"
    prelude = [f"movie='{_filter_path(png)}',format=rgba[{label}]"]
    return prelude, f"[{label}]overlay=x='{x}':y='{y}':format=auto"


OVERLAY_POSITIONS = {
    "bottom-right": "W-w-24:H-h-24",
    "bottom-left": "24:H-h-24",
    "top-right": "W-w-24:24",
    "top-left": "24:24",
}


def finish(joined: Path, proj: Path, outdir: Path, args, on_phase=None) -> tuple[Path, Path | None]:
    """Mix audio (+subs/watermark), then burn ad playlist if any.

    Returns (final_path, clean_path_or_None). When overlays are present the
    clean (overlay-free) encode is saved first as final_clean.mp4 so the
    quick overlay job can re-apply/remove ads from it without re-rendering.
    """
    music = proj / "music.mp3"
    subs = proj / "subtitles.srt"
    final = outdir / "final.mp4"
    inputs = ["-i", str(joined)]
    # NOTE: loudnorm is deliberately NOT in this graph. Mixing an infinite
    # music loop + sidechain + amix + loudnorm in one framesync graph can
    # stall forever (observed in production: CPU idle at 90% for 30+min).
    # Loudnorm runs afterwards as its own pass on the finite encoded file.
    if music.exists():
        inputs += ["-stream_loop", "-1", "-i", str(music)]
        afg = ("[1:a]aformat=channel_layouts=stereo[m];"
               "[0:a]asplit=2[v1][v2];"
               "[m][v2]sidechaincompress=threshold=0.07:ratio=4:attack=20:release=400[duckraw];"
               f"[duckraw]volume={args.music_volume}[duck];"
               "[v1][duck]amix=inputs=2:duration=first:normalize=0[a]")
    else:
        afg = "[0:a]anull[a]"

    def _loudnorm_pass(path: Path) -> Path:
        tmp_out = path.with_name(path.stem + "_ln.mp4")
        run(["ffmpeg", "-y", "-i", str(path),
             "-filter_complex", "[0:a]loudnorm=I=-14:TP=-1.5:LRA=11[aout]",
             "-map", "0:v", "-map", "[aout]",
             "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
             "-movflags", "+faststart", "-shortest", str(tmp_out)])
        shutil.move(str(tmp_out), str(path))
        return path

    def _encode(inputs_list, fg, vmap, vcodec, out_path):
        run(["ffmpeg", "-y", *inputs_list, "-filter_complex", fg, "-map", vmap, "-map", "[a]",
             *vcodec, "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
             "-movflags", "+faststart", "-shortest", str(out_path)])
        return out_path

    # Finishing encodes run on a severely CPU-throttled worker: veryfast
    # full-video passes took >30min (observed). ultrafast at crf-3 keeps
    # comparable quality (final crf 18) at several times the speed; YouTube
    # re-encodes on upload regardless.
    reenc = ["-c:v", "libx264", "-preset", "ultrafast", *VCAP, "-crf", str(max(16, int(args.crf) - 3))]

    watermark_text = (getattr(args, "watermark_text", "") or "").strip()
    base_chain = []
    subs_ass = proj / "subtitles.ass"
    if args.burn_subs and subs_ass.exists():
        # Pre-styled ASS + complex (HarfBuzz) shaping: required for correct
        # Telugu/Indic conjuncts; the subtitles filter has no shaping option.
        ass_path = subs_ass.as_posix().replace(":", "\\:")
        base_chain.append(f"ass='{ass_path}':shaping=complex")
    elif args.burn_subs and subs.exists():
        sub_path = subs.as_posix().replace(":", "\\:")
        style = (f"FontName={args.font},FontSize=15,PrimaryColour=&H00FFFFFF,"
                 "OutlineColour=&H00000000,BorderStyle=1,Outline=2,Shadow=0,MarginV=40")
        base_chain.append(f"subtitles='{sub_path}':force_style='{style}'")
    sprite_dir = proj / ".text_sprites"
    wm_prelude: list[str] = []
    wm_overlay = ""
    if watermark_text:
        wm_prelude, wm_flt = text_layer(
            "watermark", watermark_text, "", sprite_dir, "wm",
            motion=bool(getattr(args, "watermark_motion", False)),
        )
        if wm_prelude:
            wm_overlay = wm_flt  # needs a second input -> applied after the chain
        else:
            base_chain.append(wm_flt)
    if base_chain or wm_overlay:
        # Sanitize concat timestamps before filters that assume CFR timing
        # (drawtext scroll expressions, subtitles) — cheap insurance against
        # framesync stalls from copy-concatenated segment timebases.
        base_chain.insert(0, f"settb=AVTB,fps={FPS},setpts=N/({FPS}*TB)")

    def _base_graph() -> str:
        if wm_overlay:
            # An RGBA overlay can make the graph output gbrp -> x264 would then
            # encode RGB (High 4:4:4, wrong colours on players). Pin yuv420p.
            return (f"{';'.join(wm_prelude)};[0:v]{','.join(base_chain)}[vb];"
                    f"[vb]{wm_overlay},scale=out_range=tv,format=yuv420p[v]")
        return f"[0:v]{','.join(base_chain)}[v]"

    # Ad/promo playlist resolution (legacy single-overlay fallback)
    overlay_items = list(getattr(args, "overlay_items", []) or [])
    if not overlay_items:
        _lt = (getattr(args, "overlay_type", "") or "").strip().lower()
        if _lt == "scroll" and (getattr(args, "overlay_text", "") or "").strip():
            overlay_items = [{"kind": "scroll", "text": args.overlay_text, "seconds": 10**9}]
        elif _lt == "static" and getattr(args, "overlay_image_path", None):
            overlay_items = [{
                "kind": "image",
                "image_path": args.overlay_image_path,
                "position": getattr(args, "overlay_position", "bottom-right"),
                "seconds": 10**9,
            }]
    effective = []
    for it in overlay_items:
        kind = str(it.get("kind") or "").strip().lower()
        if kind in ("scroll", "text") and (it.get("text") or "").strip():
            effective.append(it)
        elif kind == "image" and it.get("image_path"):
            effective.append(it)

    def _phase(pct: int) -> None:
        if on_phase is not None:
            try:
                on_phase(pct)
            except Exception:
                pass

    if not effective:
        if base_chain:
            _encode(inputs, f"{afg};{_base_graph()}", "[v]", reenc, final)
        else:
            _encode(inputs, afg, "0:v", ["-c:v", "copy"], final)
        _loudnorm_pass(final)
        _phase(96)
        return final, None

    # Pass 1: clean encode (no ads)
    clean = outdir / "final_clean.mp4"
    if base_chain:
        _encode(inputs, f"{afg};{_base_graph()}", "[v]", reenc, clean)
    else:
        _encode(inputs, afg, "0:v", ["-c:v", "copy"], clean)
    _loudnorm_pass(clean)
    _phase(94)

    # Pass 2: burn the rotating ad playlist onto the clean master
    total_secs = sum(int(it.get("seconds") or 30) for it in effective) or 1
    starts, acc = [], 0
    for it in effective:
        starts.append(acc)
        acc += int(it.get("seconds") or 30)

    def _window(i: int, it: dict) -> str:
        s0 = starts[i]
        e0 = s0 + int(it.get("seconds") or 30)
        return f"enable='between(mod(t,{total_secs}),{s0},{e0})'"

    inputs2 = ["-i", str(clean)]
    filters: list[str] = []
    cur = "0:v"
    step = 0
    next_idx = 1
    for i, it in enumerate(effective):
        kind = str(it.get("kind") or "").strip().lower()
        nxt = f"v{step}"
        _pos = "top" if str(it.get("position") or "").startswith("top") else "bottom"
        if kind in ("scroll", "text"):
            if kind == "scroll":
                tkind, tpos = "ticker", _pos
            elif str(it.get("style") or "banner").strip().lower() == "scorebug":
                tkind, tpos = "scorebug", it.get("position") or "top-left"
            else:
                tkind, tpos = "static", _pos
            pre, flt = text_layer(tkind, it["text"], tpos, sprite_dir, f"ad{i}")
            filters.extend(pre)
            filters.append(f"[{cur}]{flt}:{_window(i, it)}[{nxt}]")
        elif kind == "image":
            inputs2 += ["-loop", "1", "-i", str(it["image_path"])]
            _scale = "-1:72" if str(it.get("style") or "banner").strip().lower() == "scorebug" else "320:-1"
            pos = OVERLAY_POSITIONS.get(
                str(it.get("position") or "bottom-right").strip().lower(),
                OVERLAY_POSITIONS["bottom-right"],
            )
            filters.append(f"[{next_idx}:v]scale={_scale}[ov{i}]")
            filters.append(f"[{cur}][ov{i}]overlay={pos}:{_window(i, it)}:format=auto[{nxt}]")
            next_idx += 1
        else:
            continue
        cur = nxt
        step += 1
    # yuv420p pinned: RGBA overlays (text sprites, PNG ads) can otherwise make
    # the graph output gbrp, which x264 encodes as RGB 4:4:4.
    filters.append(f"[{cur}]scale=out_range=tv,format=yuv420p[v]" if step else "[0:v]null[v]")
    run(["ffmpeg", "-y", *inputs2, "-filter_complex", ";".join(filters),
         "-map", "[v]", "-map", "0:a",
         *reenc, "-c:a", "copy",
         "-movflags", "+faststart", "-shortest", str(final)])
    _phase(97)
    return final, clean


def make_short(final: Path, outdir: Path, seconds: float, crf: int, out_name: str = "short.mp4") -> Path:
    """Centre-crop a 9:16 vertical cut from the start of the video for Shorts."""
    out = outdir / out_name
    run(["ffmpeg", "-y", "-i", str(final), "-t", str(seconds),
         "-vf", "crop=ih*9/16:ih,scale=1080:1920,format=yuv420p",
         "-c:v", "libx264", "-preset", "ultrafast", *VCAP, "-crf", str(max(16, int(crf) - 3)),
         "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)])
    return out


def assemble(
    project_dir: str | Path,
    *,
    burn_subs: bool = False,
    short_seconds: float = 0,
    crf: int = 21,
    music_volume: float = 0.22,
    font: str = "Noto Sans Telugu",
    watermark_text: str = "",
    watermark_motion: bool = False,
    overlay_type: str = "",
    overlay_text: str = "",
    overlay_image_path: str | None = None,
    overlay_position: str = "bottom-right",
    overlay_items: list[dict] | None = None,
    crop_bottom_pct: float = 0.0,
    keep_temp: bool = False,
    on_progress=None,
    reuse_scenes: dict | None = None,
    on_scene_rendered=None,
) -> dict:
    """
    Assemble a faceless YouTube video from a project directory.

    Args:
        project_dir: Path to project folder containing scenes.json, audio/, visuals/, etc.
        burn_subs: If True, burn subtitles.srt into the video.
        short_seconds: If > 0, also export a vertical Short of this many seconds.
        crf: Quality (18-23, lower = better/bigger).
        music_volume: Volume of background music (0.0-1.0).
        font: Installed font name for subtitles.
        watermark_text: White bold watermark text (empty = none).
        watermark_motion: If True the watermark drifts along the bottom;
            otherwise it stays static (bottom-right).
        crop_bottom_pct: Fraction (0-0.4) of the bottom cropped from every
            scene visual before scaling — strips provider watermarks.
        keep_temp: If True, don't delete the temp render directory.
        on_progress: Optional callable(done, total, scene_id) invoked after
            each scene finishes rendering (for job progress reporting).
        reuse_scenes: Optional dict mapping scene index -> pre-rendered scene
            segment path to reuse instead of rendering (render resume/cache).
        on_scene_rendered: Optional callable(index, segment_path, duration)
            invoked after a scene is freshly rendered (for cache persistence).

    Returns:
        dict with keys "final" and optionally "short" (absolute paths).
    """
    proj = Path(project_dir).resolve()
    scenes_data = json.loads((proj / "scenes.json").read_text(encoding="utf-8"))
    outdir = proj / "out"
    tmp = outdir / "_tmp"
    tmp.mkdir(parents=True, exist_ok=True)

    print(f"Rendering {len(scenes_data)} scenes...")
    files, total = [], 0.0
    for i, sc in enumerate(scenes_data):
        reused = None
        if reuse_scenes and i in reuse_scenes:
            rp = Path(reuse_scenes[i])
            if rp.exists():
                reused = rp
        if reused is not None:
            f, d = reused, duration(reused)
            print(f"  scene {i+1}/{len(scenes_data)} reused from cache ({d:.1f}s)", flush=True)
        else:
            f, d = render_scene(proj, sc, i, tmp, crf, crop_bottom_pct)
            if sc.get("quiz_fx"):
                f = apply_quiz(proj, sc["quiz_fx"], f, d, i, tmp, crf)
            print(f"  scene {i+1}/{len(scenes_data)} done ({d:.1f}s)", flush=True)
            if on_scene_rendered is not None:
                try:
                    on_scene_rendered(i, f, d)
                except Exception:
                    pass
        files.append(f)
        total += d
        if on_progress is not None:
            try:
                on_progress(i + 1, len(scenes_data), sc.get("id"))
            except Exception:
                pass

    print("Joining scenes...")
    joined = concat(files, tmp)
    print("Mixing music, loudness, subtitles...")

    # Create a simple args-like object for finish()
    class Args:
        pass
    args = Args()
    args.burn_subs = burn_subs
    args.crf = crf
    args.music_volume = music_volume
    args.font = font
    args.watermark_text = watermark_text
    args.watermark_motion = watermark_motion
    args.overlay_type = overlay_type
    args.overlay_text = overlay_text
    args.overlay_image_path = overlay_image_path
    args.overlay_position = overlay_position
    args.overlay_items = overlay_items or []

    def _phase_cb(pct: int) -> None:
        if on_progress is None:
            return
        try:
            on_progress(len(scenes_data), len(scenes_data), None, pct)
        except TypeError:
            try:
                on_progress(len(scenes_data), len(scenes_data), None)
            except Exception:
                pass
        except Exception:
            pass

    final, clean_path = finish(joined, proj, outdir, args, on_phase=_phase_cb if on_progress else None)
    print(f"Done: {final}  ({total/60:.1f} min)")

    result = {"final": str(final)}
    if clean_path is not None:
        result["clean"] = str(clean_path)
    if short_seconds:
        print(f"Cutting {short_seconds:.0f}s vertical Short...")
        short = make_short(final, outdir, short_seconds, crf)
        result["short"] = str(short)
        print(f"Done: {short}")
        _phase_cb(98)

    if not keep_temp:
        shutil.rmtree(tmp, ignore_errors=True)

    return result


def main():
    ap = argparse.ArgumentParser(description="Assemble a faceless YouTube video with FFmpeg.")
    ap.add_argument("project", type=Path)
    ap.add_argument("--burn-subs", action="store_true", help="burn subtitles.srt into the video")
    ap.add_argument("--font", default="Noto Sans Telugu", help="installed font for subtitles")
    ap.add_argument("--music-volume", type=float, default=0.22)
    ap.add_argument("--crf", type=int, default=21, help="quality: lower = better/bigger (18-23)")
    ap.add_argument("--short", type=float, default=0, help="also export a vertical Short of N seconds")
    ap.add_argument("--keep-temp", action="store_true")
    ap.add_argument("--watermark", default="", help="watermark text (white bold, bottom-right)")
    ap.add_argument("--watermark-motion", action="store_true", help="drift the watermark along the bottom")
    ap.add_argument("--crop-bottom", type=float, default=0.0, help="crop this fraction (0-0.4) off the bottom of every visual")
    ap.add_argument("--overlay-type", choices=["", "static", "scroll"], default="")
    ap.add_argument("--overlay-text", default="")
    ap.add_argument("--overlay-image", default="")
    ap.add_argument("--overlay-position", default="bottom-right")
    args = ap.parse_args()

    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            sys.exit(f"{tool} not found on PATH")

    result = assemble(
        project_dir=args.project,
        burn_subs=args.burn_subs,
        short_seconds=args.short,
        crf=args.crf,
        music_volume=args.music_volume,
        font=args.font,
        watermark_text=args.watermark,
        watermark_motion=args.watermark_motion,
        crop_bottom_pct=args.crop_bottom,
        overlay_type=args.overlay_type,
        overlay_text=args.overlay_text,
        overlay_image_path=args.overlay_image or None,
        overlay_position=args.overlay_position,
        keep_temp=args.keep_temp,
    )
    print(f"Final: {result['final']}")
    if "short" in result:
        print(f"Short: {result['short']}")


if __name__ == "__main__":
    main()
