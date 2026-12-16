"""AI visual job worker — generates scene visuals via AI providers (5.5).

Per scene, generation kind comes from scene.visual_kind:
- "image" (default): still image via IMAGE_PROVIDER (fal|gemini)
- "gif":   still image + local FFmpeg Ken Burns GIF conversion
- "video": short fal.ai video clip (pricier — use sparingly)
Stock fetching remains the free path (visual_job).
"""
from __future__ import annotations

import asyncio
import json
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.config import settings
from app.db import AsyncSessionLocal
from app.models import Channel, Job, Video
import uuid

from app.services.fal_ai import generate_image as fal_generate_image
from app.services.fal_ai import generate_video as fal_generate_video
from app.services.image_gen import generate_image_any, provider_label
from app.services.visual_prompt import (
    build_visual_prompt,
    estimate_duration_seconds,
    plan_sub_visuals,
    saved_beats,
)
from app.storage import get_storage

MAX_ATTEMPTS = 3  # 1 initial try + 2 retries (per SPEC)
_CONTENT_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".mp4": "video/mp4",
    ".mov": "video/quicktime",
    ".webm": "video/webm",
}


def run_ai_visual_job(job_id: int, scene_id: int | None = None) -> None:
    asyncio.run(_run_ai_visual_job(job_id, scene_id))


async def _log(session, job: Job, msg: str) -> None:
    ts = datetime.now(timezone.utc).strftime("%H:%M:%S")
    job.log = ((job.log or "") + f"\n[{ts}] {msg}").strip()
    await session.commit()


def _requeue(job_id: int, scene_id: int | None = None) -> None:
    import redis
    from rq import Queue

    conn = redis.from_url(settings.REDIS_URL)
    Queue("default", connection=conn).enqueue(
        "app.workers.ai_visual_job.run_ai_visual_job",
        job_id,
        scene_id,
        job_timeout=60 * 60,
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
        await _log(session, job, f"Failed: {error}")
        await session.commit()


async def _gen_image(prompt: str) -> tuple[bytes, str]:
    return await generate_image_any(prompt)


def _provider_label() -> str:
    return provider_label()


def _existing_subs(scene) -> list[dict]:
    try:
        raw = json.loads(scene.sub_visuals or "[]")
        return [x for x in raw if isinstance(x, dict) and x.get("url")] if isinstance(raw, list) else []
    except Exception:
        return []


def _final_prompt(base: str, video, channel) -> str:
    return build_visual_prompt(
        base,
        topic_anchor=video.title or video.topic or "",
        channel_style=(getattr(channel, "visual_style_prompt", None) or ""),
        style_image_desc=(getattr(channel, "style_image_desc", None) or ""),
    )


def _scene_plans(scene, video, channel) -> list[dict]:
    base = (scene.visual_prompt or scene.image_keywords or video.topic or "").strip()
    if not base:
        return []
    seg = float(getattr(channel, "visual_segment_seconds", None) or 5.0)
    duration = estimate_duration_seconds(scene.narration or "", scene.audio_duration)
    return saved_beats(getattr(scene, "visual_beats", None)) or plan_sub_visuals(
        base, scene.narration or "", duration, seg
    )


def _image_to_gif(image_bytes: bytes, seconds: int = 3, fps: int = 15, size=(1280, 720)) -> bytes:
    """Animate a still into alooping Ken Burns GIF via FFmpeg (palette-ized)."""
    frames = seconds * fps
    zoom_step = 0.15 / frames
    w, h = size
    vf = (
        f"scale={w * 2}:{h * 2}:force_original_aspect_ratio=increase,crop={w * 2}:{h * 2},"
        f"zoompan=z='1+{zoom_step}*on':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2'"
        f":d={frames}:s={w}x{h}:fps={fps},"
        "split[s0][s1];[s0]palettegen[p];[s1][p]paletteuse"
    )
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "in.img"
        dst = Path(td) / "out.gif"
        src.write_bytes(image_bytes)
        r = subprocess.run(
            ["ffmpeg", "-y", "-i", str(src), "-vf", vf, "-loop", "0", str(dst)],
            capture_output=True,
            text=True,
            timeout=300,
        )
        if r.returncode != 0:
            raise RuntimeError(f"GIF conversion failed: {r.stderr[-500:]}")
        return dst.read_bytes()


def _kind_of(scene) -> str:
    kind = (scene.visual_kind or "image").strip().lower()
    return kind if kind in ("image", "video", "gif") else "image"


async def _run_ai_visual_job(job_id: int, scene_id: int | None = None) -> None:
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
        await _log(session, job, f"AI visual job started (attempt {job.attempts})")

        result = await session.execute(
            select(Video).where(Video.id == job.video_id).options(selectinload(Video.scenes))
        )
        video = result.scalar_one_or_none()
        if not video:
            await _fail(session, job, None, "Video not found", retryable=False)
            return
        channel = await session.get(Channel, video.channel_id)

        # Resume-aware targets: missing visuals OR incomplete beat sets
        # (a previous attempt finished some beats of this scene).
        targets = []
        for s in video.scenes:
            if scene_id is not None and s.id != scene_id:
                continue
            if _kind_of(s) == "video":
                if not s.visual_url:
                    targets.append(s)
                continue
            _plans = _scene_plans(s, video, channel)
            if not _plans:
                if not s.visual_url:
                    targets.append(s)
                continue
            _existing = _existing_subs(s)
            if len(_existing) < len(_plans):
                targets.append(s)
            elif _existing and any(
                _existing[i].get("prompt") != _final_prompt(_plans[i]["prompt"], video, channel)
                for i in range(min(len(_existing), len(_plans)))
            ):
                targets.append(s)
        provider = (settings.IMAGE_PROVIDER or "fal").strip().lower()
        needs_fal = any(_kind_of(s) == "video" for s in targets) or (
            provider not in ("gemini", "pollinations", "openai", "auto") and bool(targets)
        )
        needs_gemini = provider == "gemini" and any(
            _kind_of(s) in ("image", "gif") for s in targets
        )
        needs_openai = provider == "openai" and any(
            _kind_of(s) in ("image", "gif") for s in targets
        )
        if needs_fal and not settings.FAL_API_KEY:
            await _fail(session, job, video, "FAL_API_KEY is not set", retryable=False)
            return
        if needs_gemini and not settings.GEMINI_API_KEY:
            await _fail(session, job, video, "GEMINI_API_KEY is not set", retryable=False)
            return
        if needs_openai and not settings.OPENAI_API_KEY:
            await _fail(session, job, video, "OPENAI_API_KEY is not set", retryable=False)
            return

        try:
            await _log(
                session, job,
                f"Generating {len(targets)} visual(s) via AI "
                f"(provider={_provider_label()}, video={settings.FAL_VIDEO_MODEL})…",
            )
            storage = get_storage()
            generated = 0
            failures: list[str] = []

            for scene in targets:
                await session.refresh(job)
                if job.status == "cancelled":
                    await _log(session, job, "Stopped by user — keeping finished scenes")
                    job.finished_at = datetime.now(timezone.utc)
                    await session.commit()
                    return
                base_prompt = (
                    scene.visual_prompt or scene.image_keywords or video.topic or ""
                ).strip()
                if not base_prompt:
                    failures.append(f"scene {scene.order}: no visual prompt")
                    continue
                kind = _kind_of(scene)

                # Topic anchor + channel style lock: every prompt in this video
                # shares the same subject anchor and style recipe.
                def _final(base: str) -> str:
                    return build_visual_prompt(
                        base,
                        topic_anchor=video.title or video.topic or "",
                        channel_style=(getattr(channel, "visual_style_prompt", None) or ""),
                        style_image_desc=(getattr(channel, "style_image_desc", None) or ""),
                    )

                def _store(data: bytes, ext: str) -> str:
                    # Unique key per write: reusing one deterministic URL makes
                    # browsers serve the cached old visual after a replace.
                    key = f"videos/{video.id}/visuals/{scene.order:03d}_{uuid.uuid4().hex[:8]}{ext}"
                    return storage.put_bytes(
                        key, data, _CONTENT_TYPES.get(ext, "application/octet-stream")
                    )

                if kind == "video":
                    prompt = _final(base_prompt)
                    await _log(session, job, f"Scene {scene.order}: generating video — '{prompt[:110]}…'")
                    data, ext = await fal_generate_video(prompt)
                    scene.visual_url = _store(data, ext)
                    scene.visual_type = "video"
                    scene.sub_visuals = None
                    await session.commit()
                    generated += 1
                    await _log(session, job, f"Scene {scene.order}: saved video visual")
                    continue

                # Image/GIF: one visual per ~segment_seconds of narration, so a
                # 16s scene cuts every ~5s instead of holding one still frame.
                # User-reviewed beats (if saved on the scene card) win over auto-plan;
                # beats already generated by a previous attempt are reused (resume).
                seg = float(getattr(channel, "visual_segment_seconds", None) or 5.0)
                duration = estimate_duration_seconds(scene.narration or "", scene.audio_duration)
                plans = _scene_plans(scene, video, channel)
                existing = _existing_subs(scene)
                _reused = 0
                if len(plans) > 1:
                    await _log(
                        session, job,
                        f"Scene {scene.order}: {duration:.0f}s narration -> {len(plans)} visuals (every ~{seg:.0f}s)",
                    )
                subs: list[dict] = []
                for bi, plan in enumerate(plans):
                    await session.refresh(job)
                    if job.status == "cancelled":
                        await _log(session, job, "Stopped by user — keeping finished scenes")
                        job.finished_at = datetime.now(timezone.utc)
                        await session.commit()
                        return
                    prompt = _final(plan["prompt"])
                    if (
                        bi < len(existing)
                        and existing[bi].get("prompt") == prompt
                        and existing[bi].get("url")
                    ):
                        subs.append(existing[bi])
                        _reused += 1
                        continue
                    try:
                        if kind == "gif":
                            img, _e = await _gen_image(prompt)
                            data, ext, vtype = _image_to_gif(img), ".gif", "gif"
                        else:
                            data, ext = await _gen_image(prompt)
                            vtype = "image"
                        url = _store(data, ext)
                    except Exception as e:
                        failures.append(
                            f"scene {scene.order} visual {bi + 1}/{len(plans)}: {str(e)[:140]}"
                        )
                        break
                    subs.append(
                        {
                            "url": url,
                            "type": vtype,
                            "prompt": prompt,
                            "narration": plan["narration"],
                            "words": plan["words"],
                        }
                    )
                    scene.visual_url = subs[0]["url"]
                    scene.visual_type = subs[0]["type"]
                    scene.sub_visuals = json.dumps(subs) if len(subs) > 1 else None
                    await session.commit()
                if subs:
                    generated += 1
                    job.progress = int(generated / max(1, len(targets)) * 100)
                    if _reused:
                        await _log(session, job, f"Scene {scene.order}: resumed — reused {_reused} finished visual(s)")
                    await _log(session, job, f"Scene {scene.order}: saved {len(subs)} visual(s)")

            for f in failures:
                await _log(session, job, f"Skipped {f}")

            if targets and generated == 0:
                await _fail(
                    session, job, video,
                    "No AI visuals generated. " + "; ".join(failures[:3]),
                    retryable=False,
                )
                return

            all_have = all(s.visual_url for s in video.scenes)
            if all_have and video.status not in ("rendered", "rendering"):
                video.status = "visuals_ready"
            job.status = "done"
            job.progress = 100
            job.finished_at = datetime.now(timezone.utc)
            await _log(
                session, job,
                f"Done — generated {generated}/{len(targets)} visuals"
                + (", all scenes have visuals" if all_have else ""),
            )
            await session.commit()
        except Exception as e:
            await _fail(session, job, video, str(e), scene_id=scene_id)
