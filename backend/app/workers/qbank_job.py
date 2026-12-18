"""Question bank job — Claude writes a paid question bank for a lesson.

Flow: generate (MCQ / short / long with worked solutions) → SymPy-check the
long-answer solutions → one Claude repair of flagged solutions → check again
→ save into video.lesson["qbank"]. The PDF is built on download.
"""
from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone

from app.db import AsyncSessionLocal
from app.models import Job, Video


def run_qbank_job(job_id: int) -> None:
    asyncio.run(_run_qbank_job(job_id))


async def _log(session, job: Job, msg: str) -> None:
    ts = datetime.now(timezone.utc).strftime("%H:%M:%S")
    job.log = ((job.log or "") + f"\n[{ts}] {msg}").strip()
    await session.commit()


async def _run_qbank_job(job_id: int) -> None:
    from app.config import settings
    from app.services.claude_client import fix_question_bank_long, generate_question_bank
    from app.services.lesson_notes import notes_supported
    from app.services.lesson_slides import normalize_lesson
    from app.services.question_bank import check_qbank, normalize_qbank, qbank_issues

    async with AsyncSessionLocal() as session:
        job = await session.get(Job, job_id)
        if not job or job.status == "cancelled":
            return
        job.status = "running"
        job.attempts += 1
        job.progress = 5
        await session.commit()
        video = await session.get(Video, job.video_id)
        try:
            if not video or video.kind != "lesson" or not video.lesson:
                raise ValueError("Not a lesson video")
            lesson = normalize_lesson(video.lesson)
            if not lesson["slides"]:
                raise ValueError("Write the lesson first (it has no slides yet)")
            if not notes_supported(lesson):
                raise ValueError("Question banks are available for English lessons")
            await _log(session, job, f"Writing question bank for {lesson['title']!r} (model={settings.CLAUDE_MODEL})…")
            result = await generate_question_bank(
                lesson, language=lesson.get("language") or "en-IN",
                class_name=lesson.get("class_name") or "Class 10", subject=lesson.get("subject") or "Mathematics",
                syllabus=lesson.get("syllabus") or "",
            )
            qb = normalize_qbank(result.model_dump())
            job.progress = 70
            await _log(session, job, f"Claude returned {len(qb['mcq'])} MCQ, {len(qb['short'])} short, "
                                     f"{len(qb['long'])} long")

            summary = await asyncio.to_thread(check_qbank, qb)
            await _log(session, job, f"Solution check: {summary['ok']} ok, {summary['error']} wrong, "
                                     f"{summary['unchecked']} not checkable")
            found = qbank_issues(qb)
            if found:
                request = [{"index": f["index"], "problems": [f["msg"]],
                            "item": {k: v for k, v in qb["long"][f["index"]].items() if k != "check"}} for f in found]
                try:
                    fixed = await fix_question_bank_long(request, language=lesson.get("language") or "en-IN")
                    candidate = json.loads(json.dumps(qb))
                    for fx in fixed.items:
                        if 0 <= fx.index < len(candidate["long"]) and any(f["index"] == fx.index for f in found):
                            candidate["long"][fx.index] = fx.item.model_dump()
                    candidate = normalize_qbank(candidate)
                    after = await asyncio.to_thread(check_qbank, candidate)
                    if after["error"] <= summary["error"]:
                        qb = candidate
                        await _log(session, job, f"Auto-fix: {summary['error']} → {after['error']} wrong solution(s)")
                    else:
                        await _log(session, job, "Auto-fix made it worse — kept the original")
                except Exception as e:  # repair is best-effort
                    await _log(session, job, f"Auto-fix skipped ({str(e)[:200]})")
            left = qbank_issues(qb)
            if left:
                await _log(session, job, f"⚠ {len(left)} long-answer solution(s) still flagged — review or regenerate "
                                         "before selling")

            # Save into the CURRENT lesson JSON (it may have changed meanwhile).
            await session.refresh(video)
            current = normalize_lesson(video.lesson)
            current["qbank"] = qb
            video.lesson = json.dumps(current, ensure_ascii=False)
            job.status = "done"
            job.progress = 100
            job.finished_at = datetime.now(timezone.utc)
            await _log(session, job, "Done — download the question bank PDF from 📝 Q-bank")
            await session.commit()
        except Exception as e:
            job.status = "failed"
            job.error = str(e)[:2000]
            job.finished_at = datetime.now(timezone.utc)
            await _log(session, job, f"Failed: {e}")
            await session.commit()
