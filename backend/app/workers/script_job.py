"""Script job worker — generates script and scenes via Claude (milestone 3)."""
from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone

from sqlalchemy import delete

from app.config import settings
from app.db import AsyncSessionLocal
from app.models import Channel, Job, Scene, Video
from app.services.claude_client import generate_script

MAX_ATTEMPTS = 3  # 1 initial try + 2 retries (per SPEC)


def run_script_job(job_id: int) -> None:
    """Run the script generation job (sync wrapper for RQ)."""
    asyncio.run(_run_script_job(job_id))


async def _log(session, job: Job, msg: str) -> None:
    ts = datetime.now(timezone.utc).strftime("%H:%M:%S")
    job.log = ((job.log or "") + f"\n[{ts}] {msg}").strip()
    await session.commit()


def _requeue(job_id: int) -> None:
    import redis
    from rq import Queue

    conn = redis.from_url(settings.REDIS_URL)
    Queue("default", connection=conn).enqueue(
        "app.workers.script_job.run_script_job",
        job_id,
        job_timeout=30 * 60,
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


async def _run_script_job(job_id: int) -> None:
    async with AsyncSessionLocal() as session:
        job = await session.get(Job, job_id)
        if not job:
            return
        job.status = "running"
        job.attempts += 1
        await session.commit()
        await _log(session, job, f"Script job started (attempt {job.attempts})")

        video = await session.get(Video, job.video_id)
        if not video:
            await _fail(session, job, None, "Video not found", retryable=False)
            return
        channel = await session.get(Channel, video.channel_id)
        if not channel:
            await _fail(session, job, video, "Channel not found", retryable=False)
            return

        if (video.kind or "") == "lesson":
            try:
                await _run_lesson(session, job, video, channel)
            except Exception as e:
                await _fail(session, job, video, str(e))
            return

        try:
            video.status = "scripting"
            await session.commit()
            route = settings.ANTHROPIC_BASE_URL.strip() or "api.anthropic.com"
            await _log(
                session,
                job,
                f"Generating script for topic: {video.topic!r} "
                f"(via {route}, model={settings.CLAUDE_MODEL})",
            )

            result = await generate_script(
                topic=video.topic,
                style_prompt=channel.style_prompt or "",
                language=channel.language,
                target_words=video.target_words or 1500,
                style_transcript=channel.style_transcript or "",
                style_image_desc=channel.style_image_desc or "",
            )
            await _log(session, job, f"Claude returned {len(result.scenes)} scenes; saving…")

            # Channel-standard intro / subscribe notes: inserted verbatim into
            # every generated script (start / middle / end) when configured.
            from app.services.claude_client import SceneSpec

            final_scenes = list(result.scenes)
            intro_text = (channel.intro_text or "").strip()
            mid_text = (channel.subscribe_mid_text or "").strip()
            end_text = (channel.subscribe_end_text or "").strip()
            if intro_text:
                final_scenes.insert(
                    0,
                    SceneSpec(
                        narration=intro_text,
                        visual_prompt=(
                            "Cinematic opening establishing shot, dramatic warm "
                            "documentary light, channel intro moment, no text"
                        ),
                        image_keywords="cinematic opening documentary",
                        motion="zoom_in",
                    ),
                )
            if mid_text:
                at = max(1, len(final_scenes) // 2)
                final_scenes.insert(
                    at,
                    SceneSpec(
                        narration=mid_text,
                        visual_prompt=(
                            "Warm cinematic pause moment in a documentary, soft "
                            "engaging light, viewer reminder beat, no text"
                        ),
                        image_keywords="documentary pause warm light",
                        motion="zoom_out",
                    ),
                )
            if end_text:
                final_scenes.append(
                    SceneSpec(
                        narration=end_text,
                        visual_prompt=(
                            "Cinematic closing sunset over a city skyline, "
                            "reflective documentary ending, no text"
                        ),
                        image_keywords="sunset skyline closing",
                        motion="zoom_out",
                    )
                )
            if intro_text or mid_text or end_text:
                await _log(
                    session, job,
                    f"Inserted channel intro/subscribe scenes -> {len(final_scenes)} total",
                )

            # Replace any previous scenes (idempotent re-runs)
            await session.execute(delete(Scene).where(Scene.video_id == video.id))
            video.title = result.title
            video.description = result.description
            video.tags = result.tags
            video.script = "\n".join(s.narration for s in final_scenes)
            for i, sc in enumerate(final_scenes):
                session.add(
                    Scene(
                        video_id=video.id,
                        order=i + 1,
                        narration=sc.narration,
                        visual_prompt=sc.visual_prompt,
                        image_keywords=sc.image_keywords,
                        motion=sc.motion,
                    )
                )
            video.status = "scripted"
            job.status = "done"
            job.finished_at = datetime.now(timezone.utc)
            await _log(
                session,
                job,
                f"Done — title: {result.title!r}, {len(final_scenes)} scenes",
            )
            await session.commit()
        except Exception as e:
            await _fail(session, job, video, str(e))


async def _run_lesson(session, job: Job, video: Video, channel: Channel) -> None:
    """Lesson videos: Claude writes structured slides; every spoken item
    becomes one scene showing the board up to that item (exact voice sync)."""
    from app.services.claude_client import generate_lesson
    from app.services.lesson_slides import add_channel_cta, expand_scenes, normalize_lesson, sanitize_math

    video.status = "scripting"
    await session.commit()
    try:
        meta = json.loads(video.lesson or "{}")
    except Exception:
        meta = {}
    class_name = meta.get("class_name") or "10వ తరగతి"
    subject = meta.get("subject") or "గణితం"
    await _log(session, job, f"Writing lesson: {video.topic!r} ({class_name} · {subject}, model={settings.CLAUDE_MODEL})")

    result = await generate_lesson(
        topic=video.topic,
        language=channel.language,
        target_words=video.target_words or 1300,
        class_name=class_name,
        subject=subject,
        style_prompt=channel.style_prompt or "",
    )
    lesson = normalize_lesson({
        "theme": meta.get("theme"),
        "teacher": meta.get("teacher"),
        "title": result.lesson_title or result.title,
        "subject": result.subject or subject,
        "class_name": result.class_name or class_name,
        "slides": [s.model_dump() for s in result.slides],
    })
    bad = sanitize_math(lesson)
    if bad:
        await _log(session, job, f"{len(bad)} math line(s) shown as plain text (unsupported LaTeX): {bad[:3]}")
    lesson = add_channel_cta(
        lesson, channel.intro_text, channel.subscribe_mid_text, channel.subscribe_end_text, channel.name or ""
    )
    units = expand_scenes(lesson)
    if not units:
        raise ValueError("Lesson has no spoken items")
    await _log(session, job, f"Claude returned {len(lesson['slides'])} slides -> {len(units)} scenes")

    await session.execute(delete(Scene).where(Scene.video_id == video.id))
    video.title = result.title
    video.description = result.description
    video.tags = result.tags
    video.lesson = json.dumps(lesson, ensure_ascii=False)
    video.script = "\n".join(u["narration"] for u in units)
    for i, u in enumerate(units):
        session.add(
            Scene(
                video_id=video.id,
                order=i + 1,
                narration=u["narration"],
                visual_prompt=f"Slide {u['slide'] + 1} · {u['show']}"[:900],
                motion="static",
                slide=json.dumps({"slide": u["slide"], "reveal": u["reveal"]}),
            )
        )
    video.status = "scripted"
    job.status = "done"
    job.finished_at = datetime.now(timezone.utc)
    await _log(session, job, f"Done — title: {result.title!r}, {len(units)} scenes")
    await session.commit()
