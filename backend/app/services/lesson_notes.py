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

    def _decorate(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(HexColor(ACCENT))
        canvas.rect(0, page_h - 6 * mm, page_w, 6 * mm, stroke=0, fill=1)
        canvas.setFont(bold, 8.5)
        canvas.setFillColor(HexColor(MUTED))
        canvas.drawString(margin, page_h - 11 * mm, brand.upper())
        canvas.setFont(reg, 8.5)
        canvas.drawRightString(page_w - margin, page_h - 11 * mm, title[:90])
        canvas.setStrokeColor(HexColor("#D5DAE1"))
        canvas.line(margin, 13 * mm, page_w - margin, 13 * mm)
        canvas.drawString(margin, 8.5 * mm, f"© {date.today().year} {brand} · for personal study")
        canvas.drawRightString(page_w - margin, 8.5 * mm, f"Page {doc.page}")
        canvas.restoreState()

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
        items = slide.get("items") or []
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
