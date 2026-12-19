"""PDF study notes generated from a lesson (free, instant, always in sync).

The lesson JSON that drives the video board also becomes a printable A4
handout: concept points with the teacher's explanations, every worked
example step by step (maths typeset as images), common mistakes, practice
questions with solutions and a summary box — branded with the channel name.

English lessons only: the PDF engine (reportlab) does not shape Indic
scripts, so Telugu would print with broken letters.
"""
from __future__ import annotations

import io
import re
from datetime import date
from functools import lru_cache
from pathlib import Path
from xml.sax.saxutils import escape

INK = "#1F2937"
ACCENT = "#1565C0"
GREEN = "#2E7D32"
MUTED = "#5B6472"
RED = "#E53935"
SOFT = "#EEF4FC"


def notes_supported(lesson: dict) -> bool:
    """True when every board line can print correctly (no Indic text)."""
    for s in lesson.get("slides") or []:
        for t in [s.get("title") or "", s.get("say") or ""] + [
            (it.get("show") or "") + (it.get("note") or "") + (it.get("say") or "") for it in s.get("items") or []
        ]:
            if re.search(r"[ऀ-෿]", t):
                return False
    return True


@lru_cache(maxsize=1)
def _fonts() -> tuple[str, str, str]:
    """DejaVu Sans (ships with matplotlib): full Unicode maths symbols."""
    import matplotlib
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    d = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
    names = ("NotesSans", "NotesSans-Bold", "NotesSans-Oblique")
    for name, file in zip(names, ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf", "DejaVuSans-Oblique.ttf")):
        pdfmetrics.registerFont(TTFont(name, str(d / file)))
    pdfmetrics.registerFontFamily("NotesSans", normal=names[0], bold=names[1], italic=names[2], boldItalic=names[1])
    return names


def _styles():
    from reportlab.lib.colors import HexColor
    from reportlab.lib.styles import ParagraphStyle

    reg, bold, ital = _fonts()
    base = dict(fontName=reg, textColor=HexColor(INK), fontSize=11, leading=15.5)
    return {
        "kicker": ParagraphStyle("kicker", **{**base, "fontName": bold, "fontSize": 9.5, "textColor": HexColor(ACCENT)}),
        "title": ParagraphStyle("title", **{**base, "fontName": bold, "fontSize": 24, "leading": 29, "spaceAfter": 4}),
        "meta": ParagraphStyle("meta", **{**base, "fontSize": 9.5, "textColor": HexColor(MUTED)}),
        "h2": ParagraphStyle("h2", **{**base, "fontName": bold, "fontSize": 15, "leading": 19, "textColor": HexColor(ACCENT),
                                      "spaceBefore": 14, "spaceAfter": 5}),
        "body": ParagraphStyle("body", **{**base, "spaceAfter": 5}),
        "point": ParagraphStyle("point", **{**base, "fontName": bold, "leftIndent": 14, "bulletIndent": 0, "spaceBefore": 3}),
        "explain": ParagraphStyle("explain", **{**base, "fontSize": 10, "leading": 14, "textColor": HexColor(MUTED),
                                                "leftIndent": 14, "spaceAfter": 4}),
        "note": ParagraphStyle("note", **{**base, "fontName": ital, "fontSize": 10, "leading": 13, "textColor": HexColor(GREEN)}),
        "label": ParagraphStyle("label", **{**base, "fontName": bold, "fontSize": 10, "textColor": HexColor(RED),
                                            "spaceBefore": 4, "spaceAfter": 2}),
        "num": ParagraphStyle("num", **{**base, "fontName": bold, "textColor": HexColor(ACCENT)}),
    }


def _p(text: str, style):
    from reportlab.platypus import Paragraph

    return Paragraph(escape(text or ""), style)


def _math_flowable(tex: str, max_w: float):
    """Typeset a mathtext expression as a crisp 300-dpi image (points-sized)."""
    from reportlab.platypus import Image

    from .lesson_slides import _mathtext_png, _png_size, math_to_plain

    try:
        png = _mathtext_png(tex if tex.startswith("$") else f"${tex}$", INK, 13, None, dpi=300)
    except Exception:
        return None, math_to_plain(tex)
    w, h = _png_size(png)
    pw, ph = w * 72 / 300, h * 72 / 300
    if pw > max_w:
        ph, pw = ph * max_w / pw, max_w
    return Image(io.BytesIO(png), width=pw, height=ph), None


def _strip_greeting(text: str) -> str:
    """Drop a channel greeting sentence ("Hello students, welcome to …")."""
    return re.sub(r"^\s*(hello|hi|namaste)[^.!?]*welcome to[^.!?]*[.!?]\s*", "", text or "", flags=re.I)


def _page_decorator(brand: str, title: str, footer: str, band: str = ACCENT):
    """Header band + brand/title line + footer with page numbers."""
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm

    reg, bold, _ = _fonts()
    page_w, page_h = A4
    margin = 18 * mm

    def _decorate(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(HexColor(band))
        canvas.rect(0, page_h - 6 * mm, page_w, 6 * mm, stroke=0, fill=1)
        canvas.setFont(bold, 8.5)
        canvas.setFillColor(HexColor(MUTED))
        canvas.drawString(margin, page_h - 11 * mm, brand.upper())
        canvas.setFont(reg, 8.5)
        canvas.drawRightString(page_w - margin, page_h - 11 * mm, title[:90])
        canvas.setStrokeColor(HexColor("#D5DAE1"))
        canvas.line(margin, 13 * mm, page_w - margin, 13 * mm)
        canvas.drawString(margin, 8.5 * mm, footer[:120])
        canvas.drawRightString(page_w - margin, 8.5 * mm, f"Page {doc.page}")
        canvas.restoreState()

    return _decorate


def build_notes_pdf(lesson: dict, channel_name: str = "", video_url: str | None = None,
                    maths_verified: bool = False) -> bytes:
    """A4 PDF notes for a lesson. Raises ValueError for non-English lessons."""
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.platypus import KeepTogether, SimpleDocTemplate, Spacer, Table, TableStyle

    if not notes_supported(lesson):
        raise ValueError("PDF notes are available for English lessons (Telugu text can't be typeset in PDF yet)")
    st = _styles()
    reg, bold, _ = _fonts()
    page_w, page_h = A4
    margin = 18 * mm
    frame_w = page_w - 2 * margin
    title = lesson.get("title") or "Lesson notes"
    brand = channel_name or "Lesson notes"

    _decorate = _page_decorator(brand, title, f"© {date.today().year} {brand} · for personal study")

    story = []
    kicker = " · ".join(p for p in (lesson.get("class_name"), lesson.get("subject")) if p)
    if kicker:
        story.append(_p(kicker.upper() + "  ·  STUDY NOTES", st["kicker"]))
    story.append(_p(title, st["title"]))
    meta = []
    if maths_verified:
        meta.append("✓ Every maths step checked")
    if video_url:
        meta.append(f"Watch the video lesson: {video_url}")
    if meta:
        story.append(_p("   ·   ".join(meta), st["meta"]))
    story.append(Spacer(1, 4))
    rule = Table([[""]], colWidths=[frame_w], rowHeights=[2])
    rule.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), HexColor(RED))]))
    story += [rule, Spacer(1, 8)]

    math_w = frame_w - 30
    for slide in lesson.get("slides") or []:
        typ = slide.get("type")
        # Notes keep the teacher's board content (classroom banter stays in the video).
        items = [it for it in slide.get("items") or [] if it.get("speaker") != "student"]
        if typ == "cta":
            continue
        if typ == "title":
            intro = _strip_greeting(slide.get("say") or "")
            if intro:
                story.append(_p(intro, st["body"]))
            continue

        heading = slide.get("title") or ""
        if typ == "steps":
            heading = f"Worked example: {heading}"
        elif typ == "question":
            heading = f"Practice: {heading}"
        block = [_p(heading, st["h2"])]
        if slide.get("say") and typ in ("points", "summary"):
            block.append(_p(slide["say"], st["body"]))

        rows = []  # summary items go in a shaded box
        for k, it in enumerate(items):
            show, note = it.get("show") or "", it.get("note") or ""
            if typ == "question" and k == 1:
                block.append(_p("Solution", st["label"]))
            if it.get("kind") == "math" and show:
                img, plain = _math_flowable(show, math_w)
                cell = img if img is not None else _p(plain, st["body"])
                num = f"{k + 1}." if typ == "steps" else ("•" if typ != "question" else "")
                img_w = img.drawWidth if img is not None else math_w
                beside = bool(note) and img is not None and img_w <= math_w * 0.62
                if beside:  # side note to the right of the maths, like on the board
                    row = [_p(num, st["num"]), cell, _p(note, st["note"])]
                    widths = [24, img_w + 18, math_w - img_w - 18]
                else:
                    row, widths = [_p(num, st["num"]), cell], [24, math_w]
                parts = [Table([row], colWidths=widths)]
                parts[0].setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                              ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
                if note and not beside:
                    parts.append(_p(note, st["note"].clone("n", leftIndent=24)))
                (rows if typ == "summary" else block).extend(parts)
            elif show:
                if typ == "steps":
                    para = _p(f"{k + 1}. {show}", st["point"])
                elif typ == "question" and k == 0:
                    para = _p(show, st["point"].clone("q", leftIndent=0, fontSize=12))
                else:
                    para = _p(show, st["point"])
                    para.bulletText = "•"
                parts = [para]
                if note:
                    parts.append(_p(note, st["note"].clone("n2", leftIndent=14)))
                say = it.get("say") or ""
                if say and typ in ("points", "summary") and say.strip().lower() != show.strip().lower():
                    parts.append(_p(say, st["explain"]))
                (rows if typ == "summary" else block).extend(parts)

        if typ == "summary" and rows:
            box = Table([[r] for r in rows], colWidths=[frame_w - 4])
            box.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), HexColor(SOFT)),
                ("BOX", (0, 0), (-1, -1), 1, HexColor(ACCENT)),
                ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]))
            block.append(box)
        # Keep short sections (and every example's first lines) together.
        story.append(KeepTogether(block) if len(block) <= 9 else KeepTogether(block[:4]))
        if len(block) > 9:
            story.extend(block[4:])

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=margin, rightMargin=margin,
                            topMargin=18 * mm, bottomMargin=18 * mm, title=title, author=brand,
                            subject=kicker or "Study notes")
    doc.build(story, onFirstPage=_decorate, onLaterPages=_decorate)
    return buf.getvalue()


NOTES_LINE = "📄 Free study notes (PDF): {url}"


def upload_public_notes(video_id: int, lesson: dict, channel_name: str = "", video_url: str | None = None) -> str:
    """Build the notes PDF and put it on public hosting at a STABLE address
    (re-uploads overwrite, so a link already in a description always serves
    the latest notes). Sets lesson["notes_token"/"notes_url"]; the caller
    saves the lesson."""
    import secrets

    from ..storage import put_public_bytes
    from .math_check import summarize

    token = lesson.get("notes_token") or secrets.token_urlsafe(9)
    summary = summarize(lesson)
    pdf = build_notes_pdf(lesson, channel_name, video_url, summary["ok"] > 0 and summary["error"] == 0)
    from ..config import settings

    base = settings.PUBLIC_FILES_BASE_URL.rstrip("/") + "/"
    old = lesson.get("notes_url") or ""
    # Keep the first address forever (title edits must not break old links).
    key = old[len(base):] if old.startswith(base) else f"notes/{video_id}-{token}/{notes_filename(lesson)}"
    url = put_public_bytes(key, pdf, "application/pdf")
    lesson["notes_token"], lesson["notes_url"] = token, url
    return url


def with_notes_line(description: str, url: str) -> str:
    """Description with the notes link as its first line (shown above the fold)."""
    if url in (description or ""):
        return description
    return f"{NOTES_LINE.format(url=url)}\n\n{description or ''}".rstrip()


def notes_filename(lesson: dict) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "-", lesson.get("title") or "lesson").strip("-").lower()[:60] or "lesson"
    return f"{slug}-notes.pdf"


# ---------------------------------------------------------------- question bank PDF (paid)

QBANK_BAND = "#6A1B9A"  # purple header band: tells the paid product apart from free notes


def build_qbank_pdf(lesson: dict, qbank: dict, channel_name: str = "", video_url: str | None = None) -> bytes:
    """A4 question bank: Section A MCQ, B short, C long — then the full answer
    key on new pages (MCQ answers + reasons, model answers, worked solutions)."""
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.platypus import KeepTogether, PageBreak, SimpleDocTemplate, Spacer, Table, TableStyle

    probe = {"slides": [{"title": str(q.get("q") or ""),
                         "say": " ".join(str(x) for x in [q.get("explain") or "", *(q.get("options") or []),
                                                          q.get("answer") if isinstance(q.get("answer"), str) else ""]),
                         "items": []}
                        for sec in ("mcq", "short", "long") for q in qbank.get(sec) or []]}
    if not notes_supported(lesson) or not notes_supported(probe):
        raise ValueError("Question bank PDFs are available for English lessons")
    st = _styles()
    page_w, _ = A4
    margin = 18 * mm
    frame_w = page_w - 2 * margin
    title = f"{lesson.get('title') or 'Lesson'} — Question Bank"
    brand = channel_name or "Question bank"
    mcq, short, long = qbank.get("mcq") or [], qbank.get("short") or [], qbank.get("long") or []
    purple = HexColor(QBANK_BAND)
    h2 = st["h2"].clone("qh2", textColor=purple)
    qstyle = st["body"].clone("q", fontName=_fonts()[1], spaceBefore=6, spaceAfter=2, leftIndent=22, firstLineIndent=-22)
    opt = st["body"].clone("opt", fontSize=10.5, leading=14, spaceAfter=0)
    ans = st["body"].clone("ans", fontSize=10.5, leading=14.5, leftIndent=22)

    story = []
    kicker = " · ".join(p for p in (lesson.get("class_name"), lesson.get("subject")) if p)
    story.append(_p((kicker.upper() + "  ·  " if kicker else "") + "QUESTION BANK", st["kicker"].clone("k", textColor=purple)))
    story.append(_p(title, st["title"]))
    verified = sum(1 for lq in long if (lq.get("check") or {}).get("status") == "ok")
    meta = [f"{len(mcq)} MCQs · {len(short)} short answer · {len(long)} long answer · full answer key"]
    if long and verified == len(long):
        meta.append("✓ Worked solutions checked")
    if video_url:
        meta.append(f"Video lesson: {video_url}")
    story.append(_p("   ·   ".join(meta), st["meta"]))
    story.append(Spacer(1, 4))
    rule = Table([[""]], colWidths=[frame_w], rowHeights=[2])
    rule.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), purple)]))
    story += [rule, Spacer(1, 6)]

    n = 0
    if mcq:
        story.append(_p("Section A — Multiple choice (1 mark each)", h2))
        for m in mcq:
            n += 1
            letters = "abcd"
            cells = [_p(f"({letters[k]}) {o}", opt) for k, o in enumerate(m["options"])]
            grid = Table([cells[:2], cells[2:]], colWidths=[(frame_w - 22) / 2] * 2)
            grid.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 1),
                                      ("BOTTOMPADDING", (0, 0), (-1, -1), 1), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
            wrap = Table([["", grid]], colWidths=[22, frame_w - 22])
            wrap.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
            story.append(KeepTogether([_p(f"{n}. {m['q']}", qstyle), wrap]))
    if short:
        story.append(_p("Section B — Short answer (2 marks each)", h2))
        for s in short:
            n += 1
            story.append(_p(f"{n}. {s['q']}", qstyle))
    if long:
        story.append(_p("Section C — Long answer (4 marks each)", h2))
        for lq in long:
            n += 1
            story.append(_p(f"{n}. {lq['q']}", qstyle))

    # ---- Answer key
    story.append(PageBreak())
    story.append(_p("Answer key", st["title"].clone("akt", fontSize=20, leading=24, textColor=purple)))
    story.append(_p("Try every question first — then check here.", st["meta"]))
    n = 0
    if mcq:
        story.append(_p("Section A — Multiple choice", h2))
        for m in mcq:
            n += 1
            letter = "abcd"[m["answer"]]
            story.append(_p(f"{n}. ({letter}) {m['options'][m['answer']]}", qstyle.clone("a1", spaceBefore=3)))
            if m.get("explain"):
                story.append(_p(m["explain"], st["explain"].clone("ex", leftIndent=22)))
    if short:
        story.append(_p("Section B — Short answer", h2))
        for s in short:
            n += 1
            story.append(KeepTogether([_p(f"{n}. {s['q']}", qstyle), _p(s["answer"], ans)]))
    if long:
        story.append(_p("Section C — Long answer (worked solutions)", h2))
        math_w = frame_w - 52
        for lq in long:
            n += 1
            block = [_p(f"{n}. {lq['q']}", qstyle)]
            for step in lq["steps"]:
                if step["kind"] == "math":
                    img, plain = _math_flowable(step["show"], math_w)
                    cell = img if img is not None else _p(plain, ans)
                    row = Table([["", cell]], colWidths=[30, math_w + 22])
                    row.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 2),
                                             ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
                    block.append(row)
                else:
                    block.append(_p(step["show"], ans.clone("st", leftIndent=30, textColor=HexColor(MUTED))))
            if lq.get("answer"):
                block.append(_p(f"Answer: {lq['answer']}", ans.clone("fa", fontName=_fonts()[1], textColor=HexColor(GREEN),
                                                                     leftIndent=30, spaceBefore=3, spaceAfter=6)))
            story.append(KeepTogether(block[:4]))
            story.extend(block[4:])

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=margin, rightMargin=margin,
                            topMargin=18 * mm, bottomMargin=18 * mm, title=title, author=brand,
                            subject=kicker or "Question bank")
    footer = f"© {date.today().year} {brand} · Licensed for the buyer's personal use — please don't share or resell"
    deco = _page_decorator(brand, title, footer, band=QBANK_BAND)
    doc.build(story, onFirstPage=deco, onLaterPages=deco)
    return buf.getvalue()


def qbank_filename(lesson: dict) -> str:
    return notes_filename(lesson).replace("-notes.pdf", "-question-bank.pdf")


def with_top_lines(description: str, lines: list[tuple[str, str]]) -> str:
    """Description with these (url, line) pairs as its first lines, in this
    order (notes, then question bank). Lines already present are moved, not
    duplicated."""
    lines = [(u, ln) for u, ln in lines if u]
    if not lines:
        return description
    keep = [ln for ln in (description or "").splitlines() if not any(u in ln for u, _ in lines)]
    body = "\n".join(keep).strip()
    return "\n".join(ln for _, ln in lines) + (f"\n\n{body}" if body else "")
