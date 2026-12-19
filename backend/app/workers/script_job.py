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


async def _verify_lesson_math(session, job: Job, lesson: dict, language: str, class_name: str, subject: str) -> dict:
    """SymPy-check every math step; slides with wrong steps go back to Claude
    once for a fix (board + spoken words), then are checked again. Anything
    still wrong is left flagged for review in the editor."""
    from app.services.claude_client import fix_lesson_math
    from app.services.lesson_slides import normalize_lesson, sanitize_math
    from app.services.math_check import check_lesson, issues

    summary = await asyncio.to_thread(check_lesson, lesson)
    await _log(session, job, f"Maths check: {summary['ok']} ok, {summary['error']} wrong, "
                             f"{summary['unchecked']} not checkable")
    found = issues(lesson)
    if not found:
        return lesson
    for it in found[:5]:
        await _log(session, job, f"  ✗ slide {it['slide'] + 1} item {it['item'] + 1}: {it['show']} — {it['msg']}")
    by_slide: dict[int, list[str]] = {}
    for it in found:
        by_slide.setdefault(it["slide"], []).append(f"item {it['item'] + 1} ({it['show']}): {it['msg']}")
    request = [{"index": i, "slide": {k: v for k, v in lesson["slides"][i].items()}, "problems": probs}
               for i, probs in by_slide.items()]
    for r in request:
        r["slide"]["items"] = [{k: v for k, v in x.items() if k != "check"} for x in r["slide"]["items"]]
    try:
        fixed = await fix_lesson_math(request, language=language, class_name=class_name, subject=subject)
    except Exception as e:  # a failed repair must not lose the lesson
        await _log(session, job, f"Maths auto-fix skipped ({str(e)[:200]}) — review flagged steps in the editor")
        return lesson
    candidate = {**lesson, "slides": list(lesson["slides"])}
    for fs in fixed.slides:
        if fs.index in by_slide and 0 <= fs.index < len(candidate["slides"]):
            candidate["slides"][fs.index] = fs.slide.model_dump()
    candidate = normalize_lesson(candidate)
    sanitize_math(candidate)
    after = await asyncio.to_thread(check_lesson, candidate)
    if after["error"] > summary["error"]:
        await _log(session, job, f"Maths auto-fix made it worse ({after['error']} wrong) — kept the original; "
                                 "review flagged steps in the editor")
        return lesson
    await _log(session, job, f"Maths auto-fix: {summary['error']} → {after['error']} wrong step(s)"
                             + ("" if not after["error"] else " — review the rest in the editor"))
    return candidate


async def _run_lesson(session, job: Job, video: Video, channel: Channel) -> None:
    """Lesson videos: Claude writes structured slides; every spoken item
    becomes one scene showing the board up to that item (exact voice sync)."""
    from app.services.claude_client import generate_lesson
    from app.services.claude_client import extend_lesson
    from app.services.lesson_slides import (add_channel_cta, expand_scenes, insert_extra_slides, normalize_lesson,
                                            sanitize_math, scene_student, spoken_words, student_voice)

    video.status = "scripting"
    await session.commit()
    try:
        meta = json.loads(video.lesson or "{}")
    except Exception:
        meta = {}
    if meta.get("format") == "story":
        await _run_story(session, job, video, channel, meta)
        return
    # Lessons carry their own language (new ones are English); older lessons
    # have none and follow the channel.
    language = meta.get("language") or channel.language or "te-IN"
    english = language.startswith("en")
    same_lang = language == (channel.language or "")
    class_name = meta.get("class_name") or ("Class 10" if english else "10వ తరగతి")
    subject = meta.get("subject") or ("Mathematics" if english else "గణితం")
    facts = meta.get("format") == "facts"
    if facts:
        # Facts video: the host narrates a countdown of N facts (90-120 s
        # each) over pictures; the creator's recorded clips go around it.
        from app.services.claude_client import generate_facts

        from app.services.facts_library import channel_facts, covered_headlines
        from app.services.host_clips import clip_lang as _clang

        n_facts = int(meta.get("facts_count") or 7)
        fact_seconds = int(meta.get("fact_seconds") or 105)
        class_name, subject = meta.get("class_name") or "", meta.get("subject") or "Amazing Facts"
        covered = covered_headlines(await channel_facts(session, channel.id), _clang(language), exclude_id=video.id)
        part = meta.get("part") if isinstance(meta.get("part"), int) else None
        await _log(session, job, f"Writing facts video: {video.topic!r} ({n_facts} facts × ~{fact_seconds}s, "
                                 f"{language}{f', Part {part}' if part else ''}, model={settings.CLAUDE_MODEL})"
                                 + (f" — skipping {len(covered)} facts already used on this channel" if covered else ""))
        research = ""
        if meta.get("recent"):
            from app.services.claude_client import research_recent_facts

            await _log(session, job, "Recent events mode: searching the web for this month's events…")
            research = await research_recent_facts(video.topic, n_facts, language)
            await _log(session, job, f"Found {research.count('EVENT')} recent events with sources")
        result = await generate_facts(
            topic=video.topic, n_facts=n_facts, target_words=video.target_words or 1500, language=language,
            fact_seconds=fact_seconds, covered=covered, part=part, research=research,
            full_screen=meta.get("theme") == "pictures",
            quiz=meta.get("quiz") is not False,
        )
    else:
        await _log(session, job, f"Writing lesson: {video.topic!r} ({class_name} · {subject}, {language}, "
                                 f"model={settings.CLAUDE_MODEL})")

        result = await generate_lesson(
            topic=video.topic,
            language=language,
            target_words=video.target_words or 1300,
            class_name=class_name,
            subject=subject,
            syllabus=meta.get("syllabus") or "",
            # The channel's style notes are written for its own language/videos.
            style_prompt=(channel.style_prompt or "") if same_lang else "",
        )
    lesson = normalize_lesson({
        "syllabus": meta.get("syllabus"),
        "voice": meta.get("voice"),
        "target_minutes": meta.get("target_minutes"),
        "thumb": {"title": getattr(result, "thumb_title", "") or "", "tag": getattr(result, "thumb_tag", "") or ""}
        if getattr(result, "thumb_title", "") else None,
        "pause": meta.get("pause"),
        "language": meta.get("language"),
        "theme": meta.get("theme"),
        "teacher": meta.get("teacher"),
        "student": meta.get("student"),
        "format": meta.get("format"),
        "facts_count": meta.get("facts_count"),
        "fact_seconds": meta.get("fact_seconds"),
        "series": meta.get("series"),
        "part": meta.get("part"),
        "recent": meta.get("recent"),
        "quiz": meta.get("quiz") if facts else None,
        "title": result.lesson_title or result.title,
        "subject": subject if facts else (result.subject or subject),
        "class_name": class_name if facts else (result.class_name or class_name),
        "slides": [s.model_dump() for s in result.slides],
    })
    # Make the lesson at least as long as asked: Claude often writes short,
    # so add extra worked examples (up to two rounds) until the words fit.
    target = video.target_words or 1300
    for _round in range(0 if facts else 2):  # facts: no 'more worked examples'
        words = spoken_words(lesson)
        if words >= int(target * 0.92):
            break
        await _log(session, job, f"Lesson is short: {words} of {target} spoken words — asking Claude for more examples…")
        try:
            extra = await extend_lesson(
                lesson, target - words, language=language, class_name=class_name, subject=subject,
                syllabus=meta.get("syllabus") or "",
            )
        except Exception as e:  # keep the shorter lesson rather than fail the job
            await _log(session, job, f"Could not extend the lesson: {str(e)[:200]}")
            break
        if not extra:
            break
        lesson = normalize_lesson(insert_extra_slides(lesson, extra))
    await _log(session, job, f"Lesson length: {spoken_words(lesson)} spoken words (target {target})")
    bad = sanitize_math(lesson)
    if bad:
        await _log(session, job, f"{len(bad)} math line(s) shown as plain text (unsupported LaTeX): {bad[:3]}")
    if not facts:
        lesson = await _verify_lesson_math(session, job, lesson, language, class_name, subject)
    if facts and not same_lang and not english:
        # Telugu-English facts on a channel set up in another language.
        name = channel.name or "మన channel"
        intro = f"నమస్తే friends, {name} కి welcome!"
        mid = None
        end = (f"ఈ facts లో మీకు ఏది బాగా surprise చేసింది? Comment లో చెప్పండి, "
               f"ఇలాంటి facts కోసం {name} ని subscribe చేయండి.")
    elif same_lang or not english:
        intro, mid, end = channel.intro_text, channel.subscribe_mid_text, channel.subscribe_end_text
    else:
        # Channel intro/subscribe lines are in another language: use simple
        # English lines instead of mixing languages in one lesson.
        name = channel.name or "our channel"
        intro = f"Hello students, welcome to {name}."
        mid = None
        end = (f"That's all for today's facts! Which one surprised you most? Tell me in the comments, "
               f"and subscribe to {name} for new facts every week.") if facts else (
               f"That's all for this lesson. If it helped you, like and share this video, "
               f"and subscribe to {name} for more lessons.")
        await _log(session, job, "Channel intro/subscribe lines are not in English — using built-in English lines")
    picked = None
    if facts:
        # The creator's recorded clips replace the spoken intro / mid / end lines.
        from app.services.host_clips import clip_lang, load_clips, pick_clips

        picked = pick_clips(load_clips(channel.host_clips), clip_lang(language), seed=video.id or 0)
        if picked["intro"]:
            intro = None
        if picked["engage"]:
            mid = None
        if picked["outro"]:
            end = None
        n_clips = bool(picked["intro"]) + len(picked["engage"]) + bool(picked["outro"])
        await _log(session, job, f"Your clips ({clip_lang(language)}): "
                                 f"intro {'✓' if picked['intro'] else '—'}, {len(picked['engage'])} engagement, "
                                 f"outro {'✓' if picked['outro'] else '—'}"
                                 + ("" if n_clips else " — add clips in Channel settings to appear in your videos"))
    lesson = add_channel_cta(lesson, intro, mid, end, channel.name or "")
    units = expand_scenes(lesson)
    if not units:
        raise ValueError("Lesson has no spoken items")
    if picked:
        from app.services.host_clips import plan_host_scenes

        fact_slides = [i for i, s in enumerate(lesson["slides"])
                       if s["type"] == "points" and s["title"].lstrip().startswith("#")]
        units = plan_host_scenes(units, fact_slides, picked)
    await _log(session, job, f"Claude returned {len(lesson['slides'])} slides -> {len(units)} scenes")

    await session.execute(delete(Scene).where(Scene.video_id == video.id))
    video.title = result.title
    video.description = result.description
    video.tags = result.tags
    video.lesson = json.dumps(lesson, ensure_ascii=False)
    video.script = "\n".join(u["host"]["text"] if "host" in u else u["narration"] for u in units)
    for i, u in enumerate(units):
        if "host" in u:
            # The creator's recorded clip: its own picture and sound (no TTS, no slide).
            from app.services.host_clips import HOST_MOTION, SLOT_LABELS

            c = u["host"]
            session.add(Scene(
                video_id=video.id,
                order=i + 1,
                narration=c["text"],
                visual_prompt=f"🎬 Your clip · {SLOT_LABELS[u['slot']]}" + (f" · {c['label']}" if c["label"] else ""),
                motion=HOST_MOTION,
                visual_url=c["url"],
                visual_type="video",
                audio_url=c["url"],
                audio_duration=c["duration"] or None,
            ))
            continue
        spec = {"slide": u["slide"], "reveal": u["reveal"]}
        # The teacher's voice (lesson setting) on every scene; None = channel
        # voice. A student's lines use the student voice.
        voice = student_voice(lesson) if scene_student(lesson, spec) else (lesson.get("voice") or {})
        session.add(
            Scene(
                video_id=video.id,
                order=i + 1,
                narration=u["narration"],
                visual_prompt=(("🙋 Student · " if scene_student(lesson, spec) else "")
                               + f"Slide {u['slide'] + 1} · {u['show']}")[:900],
                motion="static",
                slide=json.dumps(spec),
                voice_id=voice.get("id"),
                tts_model=voice.get("model"),
                tts_pace=voice.get("pace"),
            )
        )
    video.status = "scripted"
    job.status = "done"
    job.finished_at = datetime.now(timezone.utc)
    await _log(session, job, f"Done — title: {result.title!r}, {len(units)} scenes")
    await session.commit()


async def _run_story(session, job: Job, video: Video, channel: Channel, meta: dict) -> None:
    """Web series episode: plan the week if needed → Claude writes the episode
    → one scene per spoken line, voiced in that character's voice."""
    from app.models import Series
    from app.services.claude_client import plan_next_week, write_episode
    from app.services.lesson_slides import normalize_lesson
    from app.services.series import (EPISODES_PER_WEEK, _plan, dump_bible, episode_plan, load_bible, story_lesson,
                                     story_units, unit_voice)

    series = await session.get(Series, video.series_id or meta.get("series_id") or 0)
    if series is None:
        raise ValueError("This episode's series no longer exists")
    bible = load_bible(series.bible)
    if not bible.get("characters"):
        raise ValueError("Set up the series first (characters are not ready)")
    n = int(video.episode_no or meta.get("episode") or 1)
    language = series.language
    if episode_plan(bible, n) is None:
        first = ((n - 1) // EPISODES_PER_WEEK) * EPISODES_PER_WEEK + 1
        await _log(session, job, f"Planning the next week (episodes {first}-{first + 5}) with Claude…")
        week = await plan_next_week(bible, language, series.episode_minutes, first)
        bible["weeks"].append([_plan(p.model_dump(), first + i) for i, p in enumerate(week.episodes)][:EPISODES_PER_WEEK])
        await session.refresh(series)
        cur = load_bible(series.bible)
        cur["weeks"] = bible["weeks"]
        series.bible = dump_bible(cur)
        await session.commit()
        bible = cur
    words = video.target_words or 2000
    plan = episode_plan(bible, n) or {}
    await _log(session, job, f"Writing episode {n}: {plan.get('title', '')!r} ({series.episode_minutes} min, "
                             f"≥{words} words, {language}, model={settings.CLAUDE_MODEL})")
    result = await write_episode(bible, language, series.episode_minutes, words, n)
    lesson = normalize_lesson({**story_lesson(bible, result.model_dump(), n, language, series.id),
                               "auto_make": meta.get("auto_make") is True,
                               "pause": meta.get("pause") or "short"})
    units = story_units(lesson)
    spoken = sum(len(u["narration"].split()) for u in units)
    await _log(session, job, f"Episode {n}: {len(lesson['slides']) - 1} scenes, {len(units)} lines, {spoken} words")

    # Remember what happened (continuity for the next episodes).
    await session.refresh(series)
    cur = load_bible(series.bible)
    cur.setdefault("summaries", {})[str(n)] = result.summary[:1500]
    series.bible = dump_bible(cur)

    await session.execute(delete(Scene).where(Scene.video_id == video.id))
    video.title = result.youtube_title[:500]
    video.description = result.description
    video.tags = result.tags
    video.lesson = json.dumps(lesson, ensure_ascii=False)
    video.script = "\n".join(u["narration"] for u in units)
    from app.services.series import find_char

    for i, u in enumerate(units):
        v = unit_voice(cur, u, language)
        who = find_char(cur, u["char"])
        session.add(Scene(
            video_id=video.id,
            order=i + 1,
            narration=u["narration"],
            visual_prompt=(f"{who['name'] if who else 'Narrator'} · {u['emotion']} · {u['show']}")[:900],
            motion="static",
            slide=json.dumps({"slide": u["slide"], "reveal": u["reveal"]}),
            voice_id=v.get("id"),
            tts_model=v.get("model"),
            tts_pace=v.get("pace"),
        ))
    video.status = "scripted"
    job.status = "done"
    job.finished_at = datetime.now(timezone.utc)
    await _log(session, job, f"Done — {video.title!r}, {len(units)} scenes")
    await session.commit()
    from app.workers.autochain import chain_next

    await chain_next(video, "script", lambda m: _log(session, job, m))
