"""Paid question banks: cleaning, SymPy-checked solutions, PDF, description links."""
import json

import pytest

from app.services.lesson_notes import build_qbank_pdf, qbank_filename, with_top_lines
from app.services.lesson_slides import normalize_lesson
from app.services.question_bank import (
    QBANK_LINE,
    check_qbank,
    normalize_qbank,
    qbank_issues,
    qbank_payload,
)

LESSON = {"language": "en-IN", "title": "Quadratic Equations", "class_name": "Class 10", "subject": "Mathematics",
          "slides": [{"type": "points", "title": "Standard form", "say": "",
                      "items": [{"kind": "math", "show": "ax^2+bx+c=0", "say": "."}]}]}

RAW = {
    "mcq": [
        {"q": "Roots of x² − 5x + 6 = 0?", "options": ["2, 3", "−2, −3", "1, 6", "−1, 6"], "answer": 0, "explain": "(x−2)(x−3)"},
        {"q": "bad: 3 options", "options": ["a", "b", "c"], "answer": 0, "explain": ""},
        {"q": "bad answer index", "options": ["a", "b", "c", "d"], "answer": 7, "explain": ""},
    ],
    "short": [{"q": "Is 2 a root of x² − 4 = 0?", "answer": "Yes: 4 − 4 = 0."}, {"q": "", "answer": "x"}],
    "long": [
        {"q": "Solve x² − 4x − 5 = 0.", "answer": "x = 5 or x = −1", "steps": [
            {"kind": "math", "show": "x^2 - 4x - 5 = 0"}, {"kind": "math", "show": "(x-5)(x+1) = 0"},
            {"kind": "math", "show": "x = 5 \\quad \\mathrm{or} \\quad x = -1"}]},
        {"q": "Solve x² − 4x − 5 = 0 (wrong).", "answer": "x = 5 or 1", "steps": [
            {"kind": "math", "show": "x^2 - 4x - 5 = 0"}, {"kind": "math", "show": "(x-5)(x-1) = 0"}]},
        {"q": "Bad LaTeX becomes text", "answer": "", "steps": [{"kind": "math", "show": "\\begin{x}"}]},
    ],
}


def test_normalize_drops_malformed_questions():
    qb = normalize_qbank(RAW)
    assert len(qb["mcq"]) == 1 and len(qb["short"]) == 1 and len(qb["long"]) == 3
    assert qb["long"][2]["steps"][0]["kind"] == "text"
    assert qb["created"]


def test_long_solutions_are_sympy_checked():
    qb = normalize_qbank(RAW)
    summary = check_qbank(qb)
    assert summary == {"ok": 1, "error": 1, "unchecked": 1}
    found = qbank_issues(qb)
    assert len(found) == 1 and found[0]["index"] == 1 and "x = 1" in found[0]["msg"]


def test_qbank_survives_lesson_saves_and_payload():
    lesson = normalize_lesson(LESSON)
    assert qbank_payload(lesson) == {"ready": False, "store_url": None}
    qb = normalize_qbank(RAW)
    check_qbank(qb)
    lesson["qbank"], lesson["qbank_url"] = qb, "https://imojo.in/abc"
    again = normalize_lesson(json.loads(json.dumps(lesson)))
    p = qbank_payload(again)
    assert p["ready"] and p["mcq"] == 1 and p["long"] == 3 and p["verified"] == 1
    assert p["store_url"] == "https://imojo.in/abc" and len(p["issues"]) == 1


def test_qbank_pdf_builds_with_answer_key():
    lesson = normalize_lesson(LESSON)
    qb = normalize_qbank(RAW)
    check_qbank(qb)
    pdf = build_qbank_pdf(lesson, qb, "Smart Study", "https://youtu.be/x")
    assert pdf[:5] == b"%PDF-" and len(pdf) > 15_000
    assert b"/Count 2" in pdf  # questions page + answer-key page
    assert qbank_filename(lesson) == "quadratic-equations-question-bank.pdf"
    te = {**qb, "short": [{"q": "వర్గ సమీకరణం", "answer": "x"}]}
    with pytest.raises(ValueError):
        build_qbank_pdf(lesson, te)


def test_description_lines_keep_notes_first_and_never_duplicate():
    notes = ("https://pub.r2.dev/n.pdf", "📄 Free study notes (PDF): https://pub.r2.dev/n.pdf")
    qbank = ("https://imojo.in/q", QBANK_LINE.format(url="https://imojo.in/q"))
    once = with_top_lines("About this lesson.", [notes])
    both = with_top_lines(once, [notes, qbank])
    assert both.splitlines()[0] == notes[1] and both.splitlines()[1] == qbank[1]
    assert both.endswith("\n\nAbout this lesson.") and both.count("imojo.in/q") == 1
    assert with_top_lines(both, [notes, qbank]) == both
    assert with_top_lines("x", [("", "")]) == "x"


def test_question_bank_prompt_formats():
    from app.services.claude_client import QBANK_SYSTEM, _lesson_digest

    text = QBANK_SYSTEM.format(language="English (India)", class_name="Class 10", subject="Mathematics",
                               syllabus="CBSE (NCERT)", n_mcq=15, n_short=8, n_long=5)
    assert "15 multiple-choice" in text and "\\frac{}{}" in text
    digest = _lesson_digest(normalize_lesson(LESSON))
    assert "Standard form" in digest and "ax^2+bx+c=0" in digest


def test_job_generates_repairs_and_saves(monkeypatch):
    from types import SimpleNamespace

    from app.models import Job, Video
    from app.services import claude_client
    from app.services.claude_client import QBankLongFixResult, QuestionBankResult
    from app.workers import qbank_job

    job = SimpleNamespace(status="queued", attempts=0, progress=0, log="", error=None, finished_at=None, video_id=1)
    video = SimpleNamespace(kind="lesson", lesson=json.dumps(LESSON))

    class FakeSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def get(self, model, _id):
            return job if model is Job else video

        async def commit(self):
            pass

        async def refresh(self, _obj):
            pass

    monkeypatch.setattr(qbank_job, "AsyncSessionLocal", lambda: FakeSession())

    async def gen(lesson, **kw):
        return QuestionBankResult.model_validate(RAW)

    async def fix(items, **kw):
        assert [i["index"] for i in items] == [1] and "check" not in items[0]["item"]
        good = {"q": "Solve x² − 4x − 5 = 0 (fixed).", "answer": "x = 5 or x = −1", "steps": [
            {"kind": "math", "show": "x^2 - 4x - 5 = 0"}, {"kind": "math", "show": "(x-5)(x+1) = 0"}]}
        return QBankLongFixResult.model_validate({"items": [{"index": 1, "item": good}]})

    monkeypatch.setattr(claude_client, "generate_question_bank", gen)
    monkeypatch.setattr(claude_client, "fix_question_bank_long", fix)
    qbank_job.run_qbank_job(5)

    assert job.status == "done", job.log
    saved = json.loads(video.lesson)["qbank"]
    assert saved["long"][1]["q"].endswith("(fixed).") and not qbank_issues(saved)
    assert "Auto-fix: 1 → 0" in job.log


def test_job_refuses_telugu_lessons(monkeypatch):
    from types import SimpleNamespace

    from app.models import Job
    from app.workers import qbank_job

    job = SimpleNamespace(status="queued", attempts=0, progress=0, log="", error=None, finished_at=None, video_id=1)
    te = {**LESSON, "language": "te-IN", "slides": [{"type": "points", "title": "వర్గ సమీకరణాలు", "say": "", "items": []}]}
    video = SimpleNamespace(kind="lesson", lesson=json.dumps(te))

    class S:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def get(self, model, _id):
            return job if model is Job else video

        async def commit(self):
            pass

    monkeypatch.setattr(qbank_job, "AsyncSessionLocal", lambda: S())
    qbank_job.run_qbank_job(6)
    assert job.status == "failed" and "English" in job.error
