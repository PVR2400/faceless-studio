"""Publish job worker: upload a video's final.mp4 to YouTube (resumable).

Arg (JSON): {privacy, title, description, tags}. The Publication row is
created by the router; this worker updates it + jobs.progress by bytes sent.
"""
from __future__ import annotations

import asyncio
import json
import subprocess
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import select

from app.db import AsyncSessionLocal
from app.services.lesson_slides import video_language
from app.models import Channel, Job, PlatformConnection, Publication, Scene, Video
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


def _resolve_thumbnail_choice(choice, has_generated: bool) -> str:
    """Unset choice defaults to the generated thumbnail (auto-created after
    render) when one exists; explicit choices are honored, with a fallback
    to first-scene when 'generated' was picked but none exists."""
    c = str(choice or "generated")
    if c not in ("generated", "firstscene", "none"):
        c = "generated"
    if c == "generated" and not has_generated:
        return "firstscene"
    return c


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
    publish_at = None
    if opts.get("publish_at"):
        try:
            publish_at = datetime.fromisoformat(str(opts["publish_at"]).replace("Z", "+00:00"))
            if publish_at.tzinfo is None:
                publish_at = publish_at.replace(tzinfo=timezone.utc)
        except ValueError:
            publish_at = None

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
        channel = await session.get(Channel, video.channel_id) if video else None
        # Fact Short: upload that Short with its own title/description (the
        # long video's notes/chapters/thumbnail/captions don't apply).
        short = None
        if video is not None and opts.get("short") is not None:
            from app.services.fact_shorts import find_short, short_description
            from app.services.lesson_slides import normalize_lesson as _nls

            try:
                short = find_short(_nls(video.lesson), int(opts["short"])) if video.lesson else None
            except Exception:
                short = None
            if not short or not short.get("url"):
                await _fail(session, job, None, "This Short no longer exists — make it again", retryable=False, arg=arg)
                return
            full = (await session.execute(
                select(Publication).where(
                    Publication.video_id == video.id, Publication.asset_kind == "video",
                    Publication.status == "done", Publication.url.is_not(None),
                ).order_by(Publication.created_at.desc())
            )).scalars().first()
            opts.update({
                "title": short.get("title"),
                "description": short_description(
                    short, video_language(video, channel.language if channel else None), full.url if full else None),
                "tags": short.get("tags") or [],
                "notes_link": False, "qbank_link": False, "chapters": False,
                "thumbnail_choice": "none", "captions": False,
            })
        if not video or (not video.final_url and short is None):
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
        # Prefer THIS job's own publication (passed in arg); the old
        # latest-per-video lookup let parallel/duplicate jobs fight over one
        # row and orphan the other in "uploading" forever.
        pub = None
        _pub_id = opts.get("publication_id")
        if _pub_id:
            try:
                pub = await session.get(Publication, int(_pub_id))
            except Exception:
                pub = None
        if pub is None and conn:
            pub = (
                (await session.execute(
                    select(Publication)
                    .where(Publication.video_id == video.id, Publication.connection_id == conn.id)
                    .order_by(Publication.created_at.desc())
                )).scalars().first()
            )
        if not conn:
            await _fail(session, job, None, "YouTube is not connected for this channel", retryable=False, arg=arg)
            return
        if pub is None:
            pub = Publication(
                video_id=video.id, connection_id=conn.id, platform="youtube",
                asset_kind="short" if short is not None else "video", privacy=privacy, status="uploading",
            )
            session.add(pub)
            await session.commit()
            await session.refresh(pub)
        else:
            pub.status = "uploading"
            pub.error = None
            pub.privacy = privacy
            pub.publish_at = publish_at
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
            _localize(storage, short["url"] if short is not None else video.final_url, local)
            _what = f"Short for fact #{short['fact']}" if short is not None else "final.mp4"
            await _log(session, job, f"Uploading {_what} ({local.stat().st_size / 1e6:.1f} MB) to YouTube…")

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

            # Lessons: free notes PDF link as the first description line
            # (best-effort — a hosting problem must never block the upload).
            _description = str(opts.get("description") or video.description or "")
            _notes_lesson = None
            _top_lines: list[tuple[str, str]] = []  # (url, line): notes first, then question bank
            if opts.get("notes_link") and video.kind == "lesson" and video.lesson:
                try:
                    from app.services.lesson_notes import NOTES_LINE, notes_supported, upload_public_notes
                    from app.services.lesson_slides import normalize_lesson

                    _notes_lesson = normalize_lesson(video.lesson)
                    if notes_supported(_notes_lesson):
                        _nurl = await asyncio.to_thread(
                            upload_public_notes, video.id, _notes_lesson, channel.name if channel else "", None
                        )
                        _top_lines.append((_nurl, NOTES_LINE.format(url=_nurl)))
                        video.lesson = json.dumps(_notes_lesson, ensure_ascii=False)
                        await session.commit()
                        await _log(session, job, f"Notes PDF link added to description: {_nurl}")
                    else:
                        _notes_lesson = None
                        await _log(session, job, "Notes link skipped: PDF notes are for English lessons")
                except Exception as _ne:
                    _notes_lesson = None
                    await _log(session, job, f"Notes link skipped ({str(_ne)[:200]})")
            if opts.get("qbank_link") and video.kind == "lesson" and video.lesson:
                try:
                    from app.services.lesson_slides import normalize_lesson as _nl
                    from app.services.question_bank import QBANK_LINE

                    _qurl = _nl(video.lesson).get("qbank_url")
                    if _qurl:
                        _top_lines.append((_qurl, QBANK_LINE.format(url=_qurl)))
                        await _log(session, job, f"Question bank link added to description: {_qurl}")
                except Exception as _qe:
                    await _log(session, job, f"Question bank link skipped ({str(_qe)[:200]})")
            if _top_lines:
                from app.services.lesson_notes import with_top_lines

                _description = with_top_lines(_description, _top_lines)
            if opts.get("chapters") and video.kind == "lesson" and video.lesson:
                try:
                    from app.services.lesson_slides import lesson_chapters, normalize_lesson as _nl2
                    from app.services.lesson_slides import scene_timing, with_chapters

                    _cl = _nl2(video.lesson)
                    _scs = (await session.execute(select(Scene).where(Scene.video_id == video.id))).scalars().all()
                    # Timings must match the uploaded MP4 (older renders had no pauses).
                    _chs = lesson_chapters(_cl, scene_timing(_cl, _scs, _cl.get("rendered_pause") or "off"))
                    if _chs:
                        _description = with_chapters(_description, _chs)
                        await _log(session, job, f"Chapter timestamps added: {len(_chs)} chapters")
                    else:
                        await _log(session, job, "Chapter timestamps skipped (needs 3+ sections of 10 s or more)")
                except Exception as _ce:
                    await _log(session, job, f"Chapter timestamps skipped ({str(_ce)[:200]})")

            _story = video.kind == "lesson" and '"format": "story"' in (video.lesson or "")
            _cat = str(opts.get("category_id") or ("27" if video.kind == "lesson" and not _story else "24"))
            if not _cat.isdigit():
                _cat = "24"
            if publish_at is not None:
                if publish_at <= datetime.now(timezone.utc) + timedelta(minutes=2):
                    # Retry ran past the slot: YouTube rejects a past publishAt,
                    # and the user wanted it public by now -> publish now.
                    await _log(session, job, f"Scheduled time {publish_at.isoformat()} already passed — publishing as public now")
                    publish_at = None
                    privacy = "public"
                    pub.privacy = "public"
                    pub.publish_at = None
                    await session.commit()
                else:
                    await _log(session, job, f"Scheduled: private until {publish_at.isoformat()} (YouTube makes it public then)")
            result = await youtube_pub.upload_video(
                local,
                access,
                title=str(opts.get("title") or video.title or video.topic or "Untitled video"),
                description=_description,
                tags=[str(t) for t in (opts.get("tags") or video.tags or [])],
                privacy=privacy,
                category_id=_cat,
                made_for_kids=opts.get("made_for_kids") is True,
                publish_at=publish_at,
                contains_synthetic_media=opts.get("contains_synthetic_media") is not False,
                language=video_language(video, channel.language if channel else None).split("-")[0],
                on_progress=_cb,
            )
            ext_id = result.get("id")
            if not ext_id:
                await _fail(session, job, pub, f"YouTube returned no video id: {str(result)[:200]}", arg=arg)
                return
            if _notes_lesson is not None:
                # Same address, now with the "Watch the video lesson" link inside.
                try:
                    from app.services.lesson_notes import upload_public_notes

                    await asyncio.to_thread(
                        upload_public_notes, video.id, _notes_lesson, channel.name if channel else "",
                        f"https://youtu.be/{ext_id}",
                    )
                except Exception as _ne:
                    await _log(session, job, f"Notes PDF video-link refresh skipped ({str(_ne)[:200]})")
            # Optional custom thumbnail (best-effort: unverified channels and
            # bad images must not fail an otherwise successful upload).
            # Default: the generated thumbnail (auto-created after render).
            _thumb_choice = _resolve_thumbnail_choice(
                opts.get("thumbnail_choice"), bool(video.thumbnail_url)
            )
            if _thumb_choice in ("generated", "firstscene"):
                try:
                    _src_url = video.thumbnail_url if _thumb_choice == "generated" else None
                    if _thumb_choice == "firstscene":
                        _sc = (
                            await session.execute(
                                select(Scene)
                                .where(Scene.video_id == video.id, Scene.visual_url.is_not(None))
                                .order_by(Scene.order)
                                .limit(1)
                            )
                        ).scalar_one_or_none()
                        _src_url = _sc.visual_url if _sc else None
                    if _src_url:
                        _tsrc = tmpdir / "thumb_src"
                        _localize(storage, _src_url, _tsrc)
                        _tjpg = tmpdir / "thumb.jpg"
                        _r = subprocess.run(
                            ["ffmpeg", "-y", "-i", str(_tsrc), "-vf",
                             "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720",
                             "-frames:v", "1", str(_tjpg)],
                            capture_output=True, text=True,
                            stdin=subprocess.DEVNULL, timeout=120,
                        )
                        if _r.returncode == 0 and _tjpg.exists():
                            await youtube_pub.set_thumbnail(ext_id, access, _tjpg)
                            await _log(session, job, f"Custom thumbnail set ({_thumb_choice})")
                        else:
                            await _log(session, job, "Thumbnail prep failed — continuing without custom thumbnail")
                    else:
                        await _log(session, job, f"Thumbnail choice '{_thumb_choice}' unavailable — continuing")
                except Exception as _te:
                    await _log(session, job, f"Thumbnail upload failed (non-fatal): {str(_te)[:200]}")

            # Captions: the SRT written by the render that produced this
            # final.mp4 (best-effort, like the thumbnail).
            if opts.get("captions") is not False:
                if not video.subtitles_url:
                    await _log(session, job, "Captions skipped: no subtitles yet — click Generate Video once to create them")
                elif not youtube_pub.has_captions_scope(conn.scopes):
                    await _log(session, job, "Captions skipped: reconnect this channel on the Publish page to allow caption uploads")
                else:
                    try:
                        _srt = tmpdir / "subtitles.srt"
                        _localize(storage, video.subtitles_url, _srt)
                        _lang = video_language(video, channel.language if channel else None).split("-")[0]
                        await youtube_pub.upload_caption(
                            ext_id, access, _srt.read_bytes(), language=_lang,
                        )
                        await _log(session, job, f"Captions uploaded ({_lang})")
                    except Exception as _ce:
                        await _log(session, job, f"Caption upload failed (non-fatal): {str(_ce)[:200]}")

            pub.external_id = ext_id
            pub.url = f"https://youtu.be/{ext_id}"
            pub.status = "done"
            if short is not None:
                try:
                    from app.services.fact_shorts import find_short as _fs
                    from app.services.lesson_slides import normalize_lesson as _nl3

                    await session.refresh(video)
                    _cur = _nl3(video.lesson)
                    _e = _fs(_cur, short["fact"])
                    if _e is not None:
                        _e["yt_url"] = f"https://youtube.com/shorts/{ext_id}"
                        video.lesson = json.dumps(_cur, ensure_ascii=False)
                except Exception as _se:
                    await _log(session, job, f"Short link not saved in the editor ({str(_se)[:120]})")
            job.status = "done"
            job.progress = 100
            job.finished_at = datetime.now(timezone.utc)
            _when = f"scheduled for {publish_at.isoformat()}" if publish_at else privacy
            if opts.get("contains_synthetic_media") is not False:
                _when += ", altered/synthetic content disclosed"
            await _log(session, job, f"Done — published: {pub.url} ({_when})")
            await session.commit()
        except Exception as e:
            msg = str(e)
            # Auth/metadata failures won't fix themselves on retry.
            retryable = "400" not in msg and "401" not in msg and "403" not in msg
            await _fail(session, job, pub, msg, retryable=retryable, arg=arg)
        finally:
            import shutil

            shutil.rmtree(tmpdir, ignore_errors=True)
