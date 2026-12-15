"""Publish job worker: upload a video's final.mp4 to YouTube (resumable).

Arg (JSON): {privacy, title, description, tags}. The Publication row is
created by the router; this worker updates it + jobs.progress by bytes sent.
"""
from __future__ import annotations

import asyncio
import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select

from app.db import AsyncSessionLocal
from app.models import Job, PlatformConnection, Publication, Video
from app.services import token_crypto, youtube_pub
from app.storage import get_storage

MAX_ATTEMPTS = 3


def run_publish_job(job_id: int, arg: str | None = None) -> None:
    asyncio.run(_run_publish_job(job_id, arg))


async def _log(session, job: Job, msg: str) -> None:
    ts = datetime.now(timezone.utc).strftime("%H:%M:%S")
    job.log = ((job.log or "") + f"\n[{ts}] {msg}").strip()
    await session.commit()


async def _fail(session, job: Job, pub: Publication | None, error: str, retryable: bool = True, arg=None) -> None:
    job.error = error
    if pub is not None:
        pub.error = error
    if retryable and job.attempts < MAX_ATTEMPTS:
        job.status = "queued"
        job.finished_at = None
        if pub is not None:
            pub.status = "queued"
        await _log(session, job, f"Attempt {job.attempts} failed: {error} — retrying")
        import redis
        from rq import Queue

        from app.config import settings

        conn = redis.from_url(settings.REDIS_URL)
        Queue("default", connection=conn).enqueue(
            "app.workers.publish_job.run_publish_job",
            job.id,
            arg,
            job_timeout=60 * 60,
            result_ttl=24 * 3600,
        )
        await session.commit()
        return
    job.status = "failed"
    job.finished_at = datetime.now(timezone.utc)
    if pub is not None:
        pub.status = "failed"
    await _log(session, job, f"Failed: {error}")
    await session.commit()


async def _run_publish_job(job_id: int, arg: str | None = None) -> None:
    try:
        opts = json.loads(arg or "{}") if isinstance(arg, str) else {}
    except Exception:
        opts = {}
    if not isinstance(opts, dict):
        opts = {}
    privacy = str(opts.get("privacy") or "private")
    if privacy not in ("private", "unlisted", "public"):
        privacy = "private"

    async with AsyncSessionLocal() as session:
        job = await session.get(Job, job_id)
        if not job:
            return
        if job.status == "cancelled":
            return
        job.status = "running"
        job.attempts += 1
        job.progress = 0
        job.error = None
        await session.commit()
        await _log(session, job, f"YouTube publish started (attempt {job.attempts}, privacy={privacy})")

        video = await session.get(Video, job.video_id) if job.video_id else None
        if not video or not video.final_url:
            await _fail(session, job, None, "Video not found or has no final.mp4", retryable=False, arg=arg)
            return
        conn = (
            (await session.execute(
                select(PlatformConnection).where(
                    PlatformConnection.channel_id == video.channel_id,
                    PlatformConnection.platform == "youtube",
                )
            )).scalar_one_or_none()
        )
        pub = (
            (await session.execute(
                select(Publication)
                .where(Publication.video_id == video.id, Publication.connection_id == conn.id if conn else Publication.id == -1)
                .order_by(Publication.created_at.desc())
            )).scalars().first()
            if conn else None
        )
        if not conn:
            await _fail(session, job, None, "YouTube is not connected for this channel", retryable=False, arg=arg)
            return
        if pub is None:
            pub = Publication(
                video_id=video.id, connection_id=conn.id, platform="youtube",
                asset_kind="video", privacy=privacy, status="uploading",
            )
            session.add(pub)
            await session.commit()
            await session.refresh(pub)
        else:
            pub.status = "uploading"
            pub.error = None
            pub.privacy = privacy
            await session.commit()

        storage = get_storage()
        tmpdir = Path(tempfile.mkdtemp(prefix="faceless-publish-"))
        try:
            # Fresh access token (refresh when expired / missing)
            access = token_crypto.decrypt(conn.access_token_enc)
            expires = conn.token_expires_at
            if not access or (expires is not None and expires <= datetime.now(timezone.utc)):
                refresh = token_crypto.decrypt(conn.refresh_token_enc)
                if not refresh:
                    await _fail(session, job, pub, "YouTube token expired and no refresh token — reconnect the channel", retryable=False, arg=arg)
                    return
                fresh = await youtube_pub.refresh_access_token(refresh)
                access = fresh.get("access_token")
                conn.access_token_enc = token_crypto.encrypt(access)
                conn.token_expires_at = youtube_pub.expiry_from(fresh.get("expires_in"))
                await session.commit()
                await _log(session, job, "Refreshed YouTube access token")

            from app.workers.render_job import _localize

            local = tmpdir / "final.mp4"
            _localize(storage, video.final_url, local)
            await _log(session, job, f"Uploading final.mp4 ({local.stat().st_size / 1e6:.1f} MB) to YouTube…")

            state = {"last_pct": -1}

            async def _progress(sent: int, total: int) -> None:
                pct = int(sent / total * 90) if total else 0
                if pct != state["last_pct"]:
                    state["last_pct"] = pct
                    job.progress = pct
                    await session.commit()

            def _cb(sent: int, total: int) -> None:
                # youtube_pub calls this synchronously per chunk; schedule the
                # DB write on the running loop (we are inside asyncio.run).
                try:
                    loop = asyncio.get_running_loop()
                    loop.create_task(_progress(sent, total))
                except RuntimeError:
                    pass

            result = await youtube_pub.upload_video(
                local,
                access,
                title=str(opts.get("title") or video.title or video.topic or "Untitled video"),
                description=str(opts.get("description") or video.description or ""),
                tags=[str(t) for t in (opts.get("tags") or video.tags or [])],
                privacy=privacy,
                on_progress=_cb,
            )
            ext_id = result.get("id")
            if not ext_id:
                await _fail(session, job, pub, f"YouTube returned no video id: {str(result)[:200]}", arg=arg)
                return
            pub.external_id = ext_id
            pub.url = f"https://youtu.be/{ext_id}"
            pub.status = "done"
            job.status = "done"
            job.progress = 100
            job.finished_at = datetime.now(timezone.utc)
            await _log(session, job, f"Done — published: {pub.url} ({privacy})")
            await session.commit()
        except Exception as e:
            msg = str(e)
            # Auth failures won't fix themselves on retry — user must reconnect.
            retryable = "401" not in msg and "403" not in msg
            await _fail(session, job, pub, msg, retryable=retryable, arg=arg)
        finally:
            import shutil

            shutil.rmtree(tmpdir, ignore_errors=True)
