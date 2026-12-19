"""Fact Shorts job — one 45-60 s vertical Short per fact of a facts video.

Arg (JSON): {"facts": [7, 3] | null (= all), "rewrite": bool}
Flow: Claude writes the Short scripts for facts without one (or all when
rewrite) → each Short: narrator voice per line (Sarvam) → vertical render →
upload → lesson JSON "shorts" entry updated (status ready / failed).
"""
from __future__ import annotations

import asyncio
import json
import shutil
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select

from app.db import AsyncSessionLocal
from app.models import Channel, Job, Scene, Video


def run_fact_shorts_job(job_id: int, arg: str | None = None) -> None:
    asyncio.run(_run(job_id, arg))


async def _log(session, job: Job, msg: str) -> None:
    ts = datetime.now(timezone.utc).strftime("%H:%M:%S")
    job.log = ((job.log or "") + f"\n[{ts}] {msg}").strip()
    await session.commit()


async def save_short(session, video: Video, entry: dict) -> None:
    """Write one Short entry into the CURRENT lesson JSON (it may have changed)."""
    from app.services.fact_shorts import fact_slides, get_shorts
    from app.services.lesson_slides import normalize_lesson

    await session.refresh(video)
    cur = normalize_lesson(video.lesson)
    lst = [s for s in get_shorts(cur) if s["fact"] != entry["fact"]] + [entry]
    order = [n for n, _, _ in fact_slides(cur)]
    cur["shorts"] = sorted(lst, key=lambda s: order.index(s["fact"]) if s["fact"] in order else 99)
    video.lesson = json.dumps(cur, ensure_ascii=False)
    await session.commit()


def _key(url: str) -> str:
    return url.split("/files/", 1)[-1] if "/files/" in url else url.lstrip("/")


async def _run(job_id: int, arg: str | None) -> None:
    from app.config import settings
    from app.render.short_render import render_short
    from app.services.claude_client import write_fact_shorts
    from app.services.fact_shorts import (
        fact_digest, fact_slides, get_shorts, short_background_png, short_caption_png, shorts_from_result,
    )
    from app.services.host_clips import HOST_MOTION
    from app.services.lesson_slides import normalize_lesson, video_language
    from app.services.sarvam_tts import SarvamAccountError, synthesize, wav_duration
    from app.storage import get_storage

    try:
        opts = json.loads(arg or "{}") if isinstance(arg, str) else {}
    except Exception:
        opts = {}
    opts = opts if isinstance(opts, dict) else {}

    async with AsyncSessionLocal() as session:
        job = await session.get(Job, job_id)
        if not job or job.status == "cancelled":
            return
        job.status = "running"
        job.attempts += 1
        job.progress = 2
        await session.commit()
        video = await session.get(Video, job.video_id)
        tmp = Path(tempfile.mkdtemp(prefix="faceless-shorts-"))
        try:
            if not video or video.kind != "lesson" or not video.lesson:
                raise ValueError("Not a facts video")
            lesson = normalize_lesson(video.lesson)
            if lesson.get("format") != "facts":
                raise ValueError("Fact Shorts are for Facts videos")
            facts = [n for n, _, _ in fact_slides(lesson)]
            if not facts:
                raise ValueError("Write the facts video first (it has no facts yet)")
            want = [int(n) for n in (opts.get("facts") or facts) if int(n) in facts]
            if not want:
                raise ValueError("None of the chosen facts exist in this video")
            channel = await session.get(Channel, video.channel_id)
            language = video_language(video, channel.language if channel else None)

            # Narrator voice: the voice the long video's narration uses.
            scenes = (await session.execute(
                select(Scene).where(Scene.video_id == video.id).order_by(Scene.order)
            )).scalars().all()
            ref = next((s for s in scenes if s.motion != HOST_MOTION and s.narration), None)
            voice_id = (ref.voice_id if ref else None) or (channel.voice_id if channel else None)
            model = (ref.tts_model if ref else None) or (channel.tts_model if channel else None) or None
            pace = (ref.tts_pace if ref and ref.tts_pace is not None else None) or (
                channel.tts_pace if channel else None) or 1.0

            # 1 · Scripts
            have = {s["fact"] for s in get_shorts(lesson) if s.get("lines")}
            to_write = want if opts.get("rewrite") else [n for n in want if n not in have]
            if to_write:
                digest = [d for d in fact_digest(lesson) if d["fact"] in to_write]
                await _log(session, job, f"Writing {len(digest)} Short script(s) with Claude "
                                         f"(model={settings.CLAUDE_MODEL}, {language})…")
                result = await write_fact_shorts(digest, language, video.title or lesson.get("title") or "",
                                                 len(facts), pace)
                await session.refresh(video)
                cur = normalize_lesson(video.lesson)
                cur["shorts"] = shorts_from_result(cur, [s.model_dump() for s in result.shorts], get_shorts(cur))
                video.lesson = json.dumps(cur, ensure_ascii=False)
                await session.commit()
                lesson = cur
                missing = [n for n in to_write if n not in {s["fact"] for s in get_shorts(cur)}]
                await _log(session, job, f"Scripts ready" + (f" — Claude skipped fact(s) {missing}" if missing else ""))
            job.progress = 15
            await session.commit()

            # 2 · Voice + render each Short
            storage = get_storage()
            pics: dict[str, Path | None] = {}

            def local_pic(url: str | None) -> Path | None:
                if not url:
                    return None
                if url not in pics:
                    try:
                        p = tmp / f"pic_{len(pics):02d}.png"
                        p.write_bytes(storage.read_bytes(_key(url)))
                        pics[url] = p
                    except Exception:
                        pics[url] = None
                return pics[url]

            todo = [s for s in get_shorts(lesson) if s["fact"] in want and s.get("lines")]
            done = 0
            for k, short in enumerate(todo):
                await session.refresh(job)
                if job.status == "cancelled":
                    await _log(session, job, "Stopped by user — keeping finished Shorts")
                    job.finished_at = datetime.now(timezone.utc)
                    await session.commit()
                    return
                n = short["fact"]
                work = tmp / f"fact_{n:02d}"
                work.mkdir(parents=True, exist_ok=True)
                try:
                    lines = []
                    bgs: dict[str | None, Path] = {}
                    for i, ln in enumerate(short["lines"]):
                        wav = await synthesize(ln["say"], language=language, voice_id=voice_id, model=model,
                                               pace=pace)
                        a = work / f"a_{i:02d}.wav"
                        a.write_bytes(wav)
                        pic = local_pic(ln.get("pic"))
                        if ln.get("pic") not in bgs:
                            b = work / f"bg_{len(bgs):02d}.png"
                            b.write_bytes(await asyncio.to_thread(
                                short_background_png, pic.read_bytes() if pic else None,
                                short.get("headline") or "", language))
                            bgs[ln.get("pic")] = b
                        c = work / f"cap_{i:02d}.png"
                        c.write_bytes(await asyncio.to_thread(short_caption_png, ln.get("show") or ""))
                        lines.append({"bg": bgs[ln.get("pic")], "cap": c, "pic": pic, "audio": a,
                                      "audio_seconds": wav_duration(wav), "pic_key": ln.get("pic")})
                    out = work / "short.mp4"
                    seconds = await asyncio.to_thread(render_short, lines, work / "render", out)
                    old = short.get("url")
                    with open(out, "rb") as fh:
                        url = storage.put_file(f"videos/{video.id}/shorts/fact-{n:02d}-{uuid.uuid4().hex[:6]}.mp4",
                                               fh, "video/mp4")
                    if old and f"videos/{video.id}/shorts/" in old:
                        try:
                            storage.delete(_key(old))
                        except Exception:
                            pass
                    entry = {**short, "status": "ready", "url": url, "duration": round(seconds, 1), "error": None}
                    await save_short(session, video, entry)
                    done += 1
                    await _log(session, job, f"Short for fact #{n} ready ({seconds:.0f} s)")
                except SarvamAccountError:
                    raise
                except (Exception, SystemExit) as e:
                    await save_short(session, video, {**short, "status": "failed", "error": str(e)[:300]})
                    await _log(session, job, f"Short for fact #{n} failed: {str(e)[:300]}")
                job.progress = 15 + int((k + 1) / max(1, len(todo)) * 84)
                await session.commit()

            job.status = "done" if done or not todo else "failed"
            if not done and todo:
                job.error = "No Short could be made — see the log"
            job.progress = 100
            job.finished_at = datetime.now(timezone.utc)
            await _log(session, job, f"Done — {done}/{len(todo)} Short(s) ready")
            await session.commit()
        except Exception as e:
            job.status = "failed"
            job.error = str(e)[:2000]
            job.finished_at = datetime.now(timezone.utc)
            await _log(session, job, f"Failed: {e}")
            await session.commit()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
