"""Paid question banks for lessons.

Claude writes MCQs, short answers and long answers with worked solutions
(`claude_client.generate_question_bank`); this module cleans the result,
SymPy-checks every long-answer solution (same checker as the lesson board)
and keeps it inside the lesson JSON under "qbank". The PDF is built by
`lesson_notes.build_qbank_pdf`; the creator sells it on an external store
(Instamojo, Gumroad…) and saves the product link as lesson["qbank_url"].
"""
from __future__ import annotations

import re
from datetime import datetime, timezone


def _clean(s) -> str:
    return re.sub(r"[ \t]+", " ", str(s or "")).strip()


def normalize_qbank(raw: dict) -> dict:
    """Keep only well-formed questions; math steps mathtext can't draw become text."""
    from .lesson_slides import math_ok, math_to_plain

    mcq = []
    for m in raw.get("mcq") or []:
        opts = [_clean(o) for o in (m.get("options") or [])][:4]
        try:
            ans = int(m.get("answer"))
        except (TypeError, ValueError):
            continue
        if len(opts) == 4 and all(opts) and 0 <= ans < 4 and _clean(m.get("q")):
            mcq.append({"q": _clean(m["q"]), "options": opts, "answer": ans, "explain": _clean(m.get("explain"))})
    short = [{"q": _clean(s.get("q")), "answer": _clean(s.get("answer"))}
             for s in raw.get("short") or [] if _clean(s.get("q")) and _clean(s.get("answer"))]
    long = []
    for lq in raw.get("long") or []:
        steps = []
        for st in lq.get("steps") or []:
            show = _clean(st.get("show")).strip("$").strip()
            if not show:
                continue
            kind = "math" if st.get("kind") == "math" else "text"
            if kind == "math" and not math_ok(f"${show}$"):
                kind, show = "text", math_to_plain(show)
            steps.append({"kind": kind, "show": show})
        if _clean(lq.get("q")) and steps:
            item = {"q": _clean(lq["q"]), "steps": steps, "answer": _clean(lq.get("answer"))}
            if isinstance(lq.get("check"), dict):
                item["check"] = lq["check"]
            long.append(item)
    out = {"mcq": mcq, "short": short, "long": long}
    out["created"] = raw.get("created") or datetime.now(timezone.utc).isoformat(timespec="seconds")
    return out


def check_qbank(qb: dict) -> dict:
    """SymPy-check each long-answer solution (mutates long[i]["check"]).
    Returns {"ok": n, "error": n, "unchecked": n} counted per question."""
    from .math_check import check_lesson

    summary = {"ok": 0, "error": 0, "unchecked": 0}
    for lq in qb.get("long") or []:
        probe = {"slides": [{"type": "steps", "title": lq["q"],
                             "items": [{"kind": s["kind"], "show": s["show"]} for s in lq["steps"]]}]}
        res = check_lesson(probe)
        items = probe["slides"][0]["items"]
        errors = [f"step {k + 1} ({it['show']}): {it['check']['msg']}"
                  for k, it in enumerate(items) if (it.get("check") or {}).get("status") == "error"]
        if errors:
            lq["check"] = {"status": "error", "msg": "; ".join(errors)[:400]}
        elif res["ok"]:
            lq["check"] = {"status": "ok", "msg": f"{res['ok']} step check(s) passed"}
        else:
            lq["check"] = {"status": "unchecked", "msg": "no checkable maths steps"}
        summary[lq["check"]["status"]] += 1
    return summary


def qbank_issues(qb: dict) -> list[dict]:
    return [{"index": i, "q": lq["q"], "msg": lq["check"]["msg"]}
            for i, lq in enumerate(qb.get("long") or []) if (lq.get("check") or {}).get("status") == "error"]


def qbank_payload(lesson: dict) -> dict | None:
    """Editor summary: counts, check status and the store link."""
    qb = lesson.get("qbank")
    if not isinstance(qb, dict):
        return {"ready": False, "store_url": lesson.get("qbank_url") or None}
    longs = qb.get("long") or []
    return {
        "ready": True,
        "mcq": len(qb.get("mcq") or []),
        "short": len(qb.get("short") or []),
        "long": len(longs),
        "verified": sum(1 for lq in longs if (lq.get("check") or {}).get("status") == "ok"),
        "issues": qbank_issues(qb),
        "created": qb.get("created"),
        "store_url": lesson.get("qbank_url") or None,
    }


QBANK_LINE = "📝 Question bank with full answers (MCQ + board-exam questions): {url}"
