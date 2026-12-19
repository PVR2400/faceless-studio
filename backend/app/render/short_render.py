"""Render a vertical 1080x1920 fact Short from per-line stills + narration.

Each line = blurred background with the headline (still) + the line's picture
in a 1080x1080 square with a slow zoom (continuous across lines that share a
picture) + the caption overlay + the line's narration. The joined Short gets a
thin yellow progress bar along the top (viewers stay when they see the end).
"""
from __future__ import annotations

from pathlib import Path

from app.render.assemble import run
from app.services.fact_shorts import PIC_SIZE, PIC_Y, SH, SW

FPS = 30
TAIL = 0.25  # pause after each line
ENC = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-r", str(FPS), "-pix_fmt", "yuv420p"]
AENC = ["-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2"]


def line_seconds(audio_seconds: float, tempo: float = 1.0) -> float:
    return audio_seconds / max(0.5, tempo) + TAIL


def pick_tempo(audio_total: float, max_seconds: float = 59.0, limit: float = 1.12) -> float:
    """Speed narration up a little (max 12 %) when a Short runs past ~1 minute."""
    if audio_total <= 0:
        return 1.0
    need = audio_total / max(1.0, max_seconds)
    return round(min(limit, max(1.0, need)), 3)


def render_line(bg: Path, cap: Path, pic: Path | None, audio: Path, dur: float, kb, tempo: float, out: Path) -> Path:
    n = max(1, int(round(dur * FPS)))
    inputs = ["-loop", "1", "-framerate", str(FPS), "-t", f"{dur:.3f}", "-i", str(bg)]
    fc = []
    if pic is not None:
        z0, z1 = (float(kb[0]), float(kb[1])) if kb else (1.0, 1.06)
        inputs += ["-i", str(pic)]
        fc.append(
            f"[1:v]scale=1440:1440:force_original_aspect_ratio=increase,crop=1440:1440,setsar=1,"
            f"zoompan=z='{z0}+({z1 - z0:.5f})*on/{n}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2'"
            f":d={n}:s={PIC_SIZE}x{PIC_SIZE}:fps={FPS}[p]"
        )
        fc.append(f"[0:v][p]overlay=0:{PIC_Y}:eof_action=repeat[b]")
        base, k = "b", 2
    else:
        base, k = "0:v", 1
    inputs += ["-loop", "1", "-framerate", str(FPS), "-t", f"{dur:.3f}", "-i", str(cap), "-i", str(audio)]
    fc.append(f"[{base}][{k}:v]overlay=0:0,format=yuv420p[v]")
    fc.append(f"[{k + 1}:a]aformat=sample_rates=48000:channel_layouts=stereo,atempo={tempo:.3f},apad[a]")
    run(["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(fc), "-map", "[v]", "-map", "[a]",
         "-t", f"{dur:.3f}", *ENC, *AENC, str(out)])
    return out


def join_with_progress(parts: list[Path], total: float, work: Path, out: Path) -> Path:
    listfile = work / "short_list.txt"
    listfile.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
    fc = (f"[0:v][1:v]overlay=x='-w+w*t/{max(0.5, total):.3f}':y=0:eval=frame:shortest=1,"
          f"format=yuv420p[v]")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listfile),
         "-f", "lavfi", "-i", f"color=c=0xFFD600:s={SW}x14:r={FPS}",
         "-filter_complex", fc, "-map", "[v]", "-map", "0:a", *ENC, "-c:a", "copy",
         "-movflags", "+faststart", "-t", f"{total:.3f}", str(out)])
    return out


def render_short(lines: list[dict], work: Path, out: Path) -> float:
    """lines: [{bg, cap, pic (Path|None), audio, audio_seconds, pic_key}] -> seconds."""
    from app.services.picture_scenes import ken_burns_slices

    work.mkdir(parents=True, exist_ok=True)
    tempo = pick_tempo(sum(ln["audio_seconds"] for ln in lines))
    durs = [line_seconds(ln["audio_seconds"], tempo) for ln in lines]
    slices = ken_burns_slices([(ln.get("pic_key") if ln.get("pic") else None, d) for ln, d in zip(lines, durs)],
                              amount=0.12)
    parts = []
    for i, (ln, d, kb) in enumerate(zip(lines, durs, slices)):
        parts.append(render_line(ln["bg"], ln["cap"], ln.get("pic"), ln["audio"], d, kb, tempo,
                                 work / f"line_{i:02d}.mp4"))
    total = sum(durs)
    join_with_progress(parts, total, work, out)
    return total


__all__ = ["render_short", "pick_tempo", "line_seconds", "SH"]
