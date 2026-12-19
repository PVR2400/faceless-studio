"""Web series jobs.

series  (arg {"series_id", "action": "setup" | "portraits", "char": id|None, "fresh": bool})
        setup: Claude writes the bible (characters, week-1 plan) → voices →
        poster → 4 mood portraits per character. portraits: (re)make one
        character's portraits (fresh = new face) or every missing portrait.
movie   (video_id = the movie video, arg {"episodes": [video ids]})
        joins the week's rendered episodes into one "full movie" video with
        Episode chapters and a movie thumbnail.
"""
from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

from app.db import AsyncSessionLocal
from app.models import Job, Series, Video


def run_series_job(job_id: int, arg: str | None = None) -> None:
    asyncio.run(_run_series(job_id, arg))


def run_movie_job(job_id: int, arg: str | None = None) -> None:
    asyncio.run(_run_movie(job_id, arg))


async def _log(session, job: Job, msg: str) -> None:
    ts = datetime.now(timezone.utc).strftime("%H:%M:%S")
    job.log = ((job.log or "") + f"\n[{ts}] {msg}").strip()
    await session.commit()


def _key(url: str) -> str:
    return url.split("/files/", 1)[-1] if "/files/" in url else url.lstrip("/")


async def portrait_image(prompt: str, seed: int) -> bytes:
    """A portrait picture; the free provider gets a fixed seed + portrait size so
    one character's moods look like the same person."""
    from app.config import settings
    from app.services.image_gen import generate_image_any
    from app.services.pollinations import generate_image as pollinations

    provider = (settings.IMAGE_PROVIDER or "").strip().lower()
    if provider == "pollinations" or (provider == "auto" and not (
            settings.FAL_API_KEY or settings.OPENAI_API_KEY or settings.GEMINI_API_KEY)):
        data, _ = await pollinations(prompt, seed=seed, width=832, height=1040, enhance=False)
        return data
    data, _ = await generate_image_any(prompt)
    return data


async def _save(session, series: Series, bible: dict) -> None:
    from app.services.series import dump_bible

    series.bible = dump_bible(bible)
    series.updated_at = datetime.now(timezone.utc)
    await session.commit()


async def make_portraits(session, job, series: Series, bible: dict, storage, only: str | None = None,
                         fresh: bool = False) -> int:
    from app.services.series import MOODS, portrait_prompt

    made = 0
    chars = [c for c in bible["characters"] if only is None or c["id"] == only]
    total = sum(len(MOODS) for _ in chars)
    for c in chars:
        if fresh:
            c["seed"] = int(c.get("seed") or 1000) + 104729
            c["portraits"] = {}
        for mood in MOODS:
            await session.refresh(job)
            if job.status == "cancelled":
                return made
            if (c.get("portraits") or {}).get(mood):
                continue
            try:
                data = await portrait_image(portrait_prompt(c, mood, series.language, bible.get("genres") or []),
                                            int(c.get("seed") or 1000))
                url = storage.put_bytes(f"series/{series.id}/chars/{c['id']}_{mood}_{uuid.uuid4().hex[:6]}.png",
                                        data, "image/png")
                c.setdefault("portraits", {})[mood] = url
                made += 1
                await _save(session, series, bible)
                await _log(session, job, f"Portrait: {c['name']} · {mood}")
            except Exception as e:
                await _log(session, job, f"Portrait skipped: {c['name']} · {mood} ({str(e)[:160]})")
            job.progress = min(99, 20 + int(made / max(1, total) * 79))
            await session.commit()
    return made


async def _run_series(job_id: int, arg: str | None) -> None:
    from app.config import settings
    from app.services.claude_client import generate_series_bible
    from app.services.image_gen import generate_image_any
    from app.services.series import background_prompt, bible_from_spec, load_bible
    from app.storage import get_storage

    try:
        opts = json.loads(arg or "{}") if isinstance(arg, str) else {}
    except Exception:
        opts = {}
    async with AsyncSessionLocal() as session:
        job = await session.get(Job, job_id)
        if not job or job.status == "cancelled":
            return
        job.status = "running"
        job.attempts += 1
        job.progress = 2
        await session.commit()
        series = await session.get(Series, int(opts.get("series_id") or 0))
        try:
            if not series:
                raise ValueError("Series not found")
            storage = get_storage()
            bible = load_bible(series.bible)
            genres = [g for g in (series.genres or "").split(",") if g]
            if opts.get("action") == "setup" or not bible.get("characters"):
                await _log(session, job, f"Writing the series bible with Claude (model={settings.CLAUDE_MODEL}, "
                                         f"{series.language}, {', '.join(genres) or 'drama'})…")
                spec = await generate_series_bible(series.language, genres, series.idea or "", series.episode_minutes)
                bible = bible_from_spec(spec.model_dump(), series.language, genres)
                bible["talking"] = bool(settings.REPLICATE_API_TOKEN)
                if settings.ELEVENLABS_API_KEY:
                    try:
                        from app.services.elevenlabs_tts import list_voices
                        from app.services.series import assign_elevenlabs_voices

                        voices = await list_voices()
                        if voices:
                            assign_elevenlabs_voices(bible, voices)
                            bible["voice_provider"] = "elevenlabs"
                            await _log(session, job, f"ElevenLabs cast: {len(voices)} voices in the account")
                    except Exception as e:
                        await _log(session, job, f"ElevenLabs voices unavailable — using Sarvam ({str(e)[:160]})")
                series.title = bible["title"][:300]
                await _save(session, series, bible)
                await _log(session, job, f"Bible ready: {bible['title']!r} — {len(bible['characters'])} characters, "
                                         f"week 1 planned")
                job.progress = 12
                await session.commit()
            if not bible.get("poster_url") and bible.get("poster_prompt"):
                try:
                    data, provider = await generate_image_any(background_prompt(bible["poster_prompt"], genres))
                    bible["poster_url"] = storage.put_bytes(f"series/{series.id}/poster_{uuid.uuid4().hex[:6]}.png",
                                                            data, "image/png")
                    await _save(session, series, bible)
                    await _log(session, job, f"Poster art ready ({provider})")
                except Exception as e:
                    await _log(session, job, f"Poster skipped ({str(e)[:160]})")
            job.progress = 20
            await session.commit()
            made = await make_portraits(session, job, series, bible, storage, opts.get("char"), opts.get("fresh") is True)
            bible.pop("error", None)
            series.status = "ready"
            await _save(session, series, bible)
            job.status = "done"
            job.progress = 100
            job.finished_at = datetime.now(timezone.utc)
            await _log(session, job, f"Done — {made} portrait(s) made")
            await session.commit()
        except Exception as e:
            job.status = "failed"
            job.error = str(e)[:2000]
            job.finished_at = datetime.now(timezone.utc)
            if series is not None:
                b = load_bible(series.bible)
                b["error"] = str(e)[:300]
                series.bible = json.dumps(b, ensure_ascii=False)
                series.status = "ready" if b.get("characters") else "failed"
            await _log(session, job, f"Failed: {e}")
            await session.commit()


def _duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                          "default=nw=1:nk=1", str(path)], capture_output=True, text=True, timeout=120)
    return float(out.stdout.strip() or 0)


async def _run_movie(job_id: int, arg: str | None) -> None:
    from sqlalchemy import select

    from app.services.lesson_slides import normalize_lesson
    from app.services.series import episode_thumbnail, load_bible, movie_chapters
    from app.storage import get_storage
    from app.workers.render_job import _localize

    try:
        opts = json.loads(arg or "{}") if isinstance(arg, str) else {}
    except Exception:
        opts = {}
    async with AsyncSessionLocal() as session:
        job = await session.get(Job, job_id)
        if not job or job.status == "cancelled":
            return
        job.status = "running"
        job.attempts += 1
        job.progress = 2
        await session.commit()
        movie = await session.get(Video, job.video_id)
        tmp = Path(tempfile.mkdtemp(prefix="faceless-movie-"))
        try:
            if not movie or not movie.series_id:
                raise ValueError("Movie video not found")
            series = await session.get(Series, movie.series_id)
            bible = load_bible(series.bible if series else None)
            ids = [int(i) for i in opts.get("episodes") or []]
            eps = (await session.execute(select(Video).where(Video.id.in_(ids)))).scalars().all()
            eps = sorted([e for e in eps if e.final_url], key=lambda e: e.episode_no or 0)
            if len(eps) < 2:
                raise ValueError("Need at least 2 rendered episodes")
            storage = get_storage()
            movie.status = "rendering"
            await session.commit()
            parts, files = [], []
            for i, e in enumerate(eps):
                p = tmp / f"ep_{i:02d}.mp4"
                _localize(storage, e.final_url, p)
                files.append(p)
                title = ""
                try:
                    title = normalize_lesson(e.lesson).get("episode_title") or ""
                except Exception:
                    pass
                parts.append((e.episode_no or i + 1, title, _duration(p)))
                job.progress = 5 + int((i + 1) / len(eps) * 45)
                await session.commit()
            await _log(session, job, f"Joining {len(eps)} episodes ({sum(p[2] for p in parts) / 60:.0f} min)…")
            listfile = tmp / "list.txt"
            listfile.write_text("".join(f"file '{p.as_posix()}'\n" for p in files), encoding="utf-8")
            out = tmp / "movie.mp4"
            r = subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listfile), "-c", "copy",
                                "-movflags", "+faststart", str(out)], capture_output=True, text=True,
                               stdin=subprocess.DEVNULL, timeout=3600)
            if r.returncode != 0 or not out.exists():
                await _log(session, job, "Fast join failed (different formats) — re-encoding, this takes longer…")
                r = subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listfile),
                                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-c:a", "aac",
                                    "-b:a", "192k", "-movflags", "+faststart", str(out)],
                                   capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=4 * 3600)
                if r.returncode != 0:
                    raise RuntimeError(f"ffmpeg failed: {r.stderr[-300:]}")
            job.progress = 85
            await session.commit()
            with open(out, "rb") as fh:
                movie.final_url = storage.put_file(f"videos/{movie.id}/final.mp4", fh, "video/mp4")
            chapters = movie_chapters(parts, series.language if series else "te-IN")
            movie.description = ((movie.description or "").strip() + "\n\n⏱ Chapters\n" + chapters).strip()
            try:
                poster = storage.read_bytes(_key(bible["poster_url"])) if bible.get("poster_url") else None
                portraits = {}
                for c in bible.get("characters") or []:
                    for mood, url in (c.get("portraits") or {}).items():
                        if mood in ("calm", "angry", "upset"):
                            try:
                                portraits[f"{c['id']}:{mood}"] = storage.read_bytes(_key(url))
                            except Exception:
                                pass
                thumb = episode_thumbnail(bible, {}, poster, portraits, series.language if series else "te-IN",
                                          movie=True)
                movie.thumbnail_url = storage.put_bytes(f"videos/{movie.id}/thumbnail.jpg", thumb, "image/jpeg")
            except Exception as te:
                await _log(session, job, f"Movie thumbnail skipped ({str(te)[:160]})")
            movie.status = "rendered"
            job.status = "done"
            job.progress = 100
            job.finished_at = datetime.now(timezone.utc)
            await _log(session, job, f"Done — full movie ready ({sum(p[2] for p in parts) / 60:.0f} min)")
            await session.commit()
        except Exception as e:
            job.status = "failed"
            job.error = str(e)[:2000]
            job.finished_at = datetime.now(timezone.utc)
            if movie is not None:
                movie.status = "failed"
            await _log(session, job, f"Failed: {e}")
            await session.commit()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
