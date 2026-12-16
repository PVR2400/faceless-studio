"""Visual job worker — fills missing scene visuals from Pexels stock photos.

Triggers: POST /videos/{id}/fetch-visuals (all missing) and
POST /scenes/{id}/fetch-visual (that scene's visual is nulled first).
Keyword source: scene.image_keywords (new scripts) or a query derived
from the visual prompt.
"""
from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.config import settings
from app.db import AsyncSessionLocal
from app.models import Channel, Job, Video
from app.services.stock import derive_query, fetch_photo_bytes, query_variants
from app.services.visual_prompt import estimate_duration_seconds, plan_sub_visuals, saved_beats
from app.storage import get_storage

MAX_ATTEMPTS = 3  # 1 initial try + 2 retries (per SPEC)


def _existing_subs(scene) -> list[dict]:
    try:
        raw = json.loads(scene.sub_visuals or "[]")
        return [x for x in raw if isinstance(x, dict) and x.get("url")] if isinstance(raw, list) else []
    except Exception:
        return []


def run_visual_job(job_id: int, scene_id: int | None = None) -> None:
    asyncio.run(_run_visual_job(job_id, scene_id))


async def _log(session, job: Job, msg: str) -> None:
    ts = datetime.now(timezone.utc).strftime("%H:%M:%S")
    job.log = ((job.log or "") + f"\n[{ts}] {msg}").strip()
    await session.commit()


def _requeue(job_id: int, scene_id: int | None = None) -> None:
    import redis
    from rq import Queue

    conn = redis.from_url(settings.REDIS_URL)
    Queue("default", connection=conn).enqueue(
        "app.workers.visual_job.run_visual_job",
        job_id,
        scene_id,
        job_timeout=30 * 60,
        result_ttl=24 * 3600,
    )


async def _fail(session, job: Job, video: Video | None, error: str, retryable: bool = True, scene_id: int | None = None) -> None:
    job.error = error
    if retryable and job.attempts < MAX_ATTEMPTS:
        job.status = "queued"
        job.finished_at = None
        await _log(session, job, f"Attempt {job.attempts} failed: {error} — retrying")
        _requeue(job.id, scene_id)
    else:
        job.status = "failed"
        job.finished_at = datetime.now(timezone.utc)
        if video is not None and video.status not in ("rendered",):
            # Leave status untouched unless it was mid-flight.
            pass
        await _log(session, job, f"Failed: {error}")
        await session.commit()


async def _run_visual_job(job_id: int, scene_id: int | None = None) -> None:
    async with AsyncSessionLocal() as session:
        job = await session.get(Job, job_id)
        if not job:
            return
        if job.status == "cancelled":
            return
        job.status = "running"
        job.attempts += 1
        job.progress = 0
        await session.commit()
        await _log(session, job, f"Visual job started (attempt {job.attempts})")

        provider = (settings.STOCK_PROVIDER or "pixabay").strip().lower()
        required = {
            "pixabay": ("PIXABAY_API_KEY", settings.PIXABAY_API_KEY),
            "pexels": ("PEXELS_API_KEY", settings.PEXELS_API_KEY),
        }.get(provider)
        if required and not required[1]:
            video = await session.get(Video, job.video_id)
            await _fail(session, job, video, f"{required[0]} is not set", retryable=False)
            return

        result = await session.execute(
            select(Video).where(Video.id == job.video_id).options(selectinload(Video.scenes))
        )
        video = result.scalar_one_or_none()
        if not video:
            await _fail(session, job, None, "Video not found", retryable=False)
            return

        try:
            channel = await session.get(Channel, video.channel_id)
            seg = float(getattr(channel, "visual_segment_seconds", None) or 5.0)

            def _stock_plans(s):
                q = s.image_keywords or derive_query(s.visual_prompt or "")
                if not q.strip():
                    return []
                dur = estimate_duration_seconds(s.narration or "", s.audio_duration)
                return saved_beats(getattr(s, "visual_beats", None)) or plan_sub_visuals(
                    q, s.narration or "", dur, seg
                )

            # Resume-aware targets: missing visuals OR incomplete beat sets.
            targets = []
            for s in video.scenes:
                if scene_id is not None and s.id != scene_id:
                    continue
                if not s.visual_url:
                    targets.append(s)
                    continue
                if len(_existing_subs(s)) < len(_stock_plans(s)):
                    targets.append(s)
            await _log(session, job, f"Fetching stock photos for {len(targets)} scene(s)…")
            storage = get_storage()
            fetched = 0
            failures: list[str] = []

            for scene in targets:
                await session.refresh(job)
                if job.status == "cancelled":
                    await _log(session, job, "Stopped by user — keeping finished scenes")
                    job.finished_at = datetime.now(timezone.utc)
                    await session.commit()
                    return
                query = scene.image_keywords or derive_query(scene.visual_prompt or "")
                if not query.strip():
                    failures.append(f"scene {scene.order}: no visual prompt/keywords")
                    continue
                # One stock photo per ~segment_seconds beat (query variants
                # give different first results per beat).
                duration = estimate_duration_seconds(scene.narration or "", scene.audio_duration)
                _saved = saved_beats(getattr(scene, "visual_beats", None))
                plans = _saved or plan_sub_visuals(query, scene.narration or "", duration, seg)
                variants = query_variants(query)
                existing = _existing_subs(scene)
                subs: list[dict] = []
                for bi, plan in enumerate(plans):
                    if _saved:
                        beat_query = derive_query(plan["prompt"]) or query
                    else:
                        beat_query = variants[bi % len(variants)] if variants else query
                    if (
                        bi < len(existing)
                        and existing[bi].get("prompt") == beat_query
                        and existing[bi].get("url")
                    ):
                        subs.append(existing[bi])
                        continue
                    got = await fetch_photo_bytes(beat_query)
                    if got is None:
                        if bi == 0:
                            failures.append(f"scene {scene.order}: no stock results for '{query}'")
                        break
                    data, ext = got
                    key = f"videos/{video.id}/visuals/{scene.order:03d}_{uuid.uuid4().hex[:8]}{ext}"
                    url = storage.put_bytes(key, data, "image/jpeg")
                    subs.append(
                        {
                            "url": url,
                            "type": "image",
                            "prompt": beat_query,
                            "narration": plan["narration"],
                            "words": plan["words"],
                        }
                    )
                    scene.visual_url = subs[0]["url"]
                    scene.visual_type = "image"
                    scene.sub_visuals = json.dumps(subs) if len(subs) > 1 else None
                    await session.commit()
                if subs:
                    fetched += 1
                    job.progress = int(fetched / max(1, len(targets)) * 100)
                    await _log(
                        session, job,
                        f"Scene {scene.order}: '{query}' -> {len(subs)} visual(s)",
                    )

            for f in failures:
                await _log(session, job, f"Skipped {f}")

            if targets and fetched == 0:
                await _fail(
                    session, job, video,
                    "No stock photos fetched. " + "; ".join(failures[:3]),
                    retryable=False,
                )
                return

            all_have = all(s.visual_url for s in video.scenes)
            if all_have and video.status not in ("rendered", "rendering"):
                video.status = "visuals_ready"
            job.status = "done"
            job.finished_at = datetime.now(timezone.utc)
            await _log(
                session, job,
                f"Done — fetched {fetched}/{len(targets)} visuals"
                + (", all scenes have visuals" if all_have else ""),
            )
            await session.commit()
        except Exception as e:
            await _fail(session, job, video, str(e), scene_id=scene_id)
