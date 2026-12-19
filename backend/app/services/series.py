"""Web series: AI-written story episodes with several voiced characters.

A Series holds the story "bible" (JSON in series.bible):
  {title, tagline, logline, setting, tone, genres, season_arc, poster_prompt,
   poster_url, characters: [{id, name, role, gender, age, look, personality,
   speech_style, voice: {model, id}, seed, portraits: {mood: url}}],
   places: {place name: background url}, weeks: [[episode plans of week 1], ...],
   summaries: {episode number: summary}, error}

Episodes are Videos (kind="lesson", lesson format "story", theme "pictures"):
  slide 0  = episode card (series title + "Episode N · title"), the narrator's
             cold open / "previously on" in its `say`
  slide k  = one story scene: title = place, bg = background prompt, bg_url,
             items = dialogue lines {char, emotion, say, show}
Each line is one Scene voiced in its character's voice (pace by emotion). On
screen ("drama cards"): the place's AI background with a slow zoom, the
speaking character's portrait card (the mood picture matching the emotion)
bright on one side, the other person in the scene dimmed on the other side,
and the line as a subtitle with the speaker's name.

Sunday movie: the week's rendered episodes joined into one video with an
"Episode N" chapter list.
"""
from __future__ import annotations

import io
import json
import re

from app.services.elevenlabs_tts import PROVIDER_PREFIX, acted_text, is_elevenlabs, strip_tags

W, H = 1920, 1080
GENRES = ["Comedy", "Thriller", "Horror", "Horror comedy", "Love", "Romantic", "Family drama", "Action",
          "Mystery", "Crime drama", "Fantasy", "Sci-fi", "Village drama", "College life", "Office comedy"]
ROLES = ["hero", "heroine", "villain", "comic", "friend", "parent", "elder", "kid", "support"]
MOODS = ["calm", "happy", "angry", "upset"]
EMOTIONS = ["calm", "happy", "laugh", "excited", "romantic", "teasing", "proud", "angry", "rude", "shout",
            "annoyed", "sarcastic", "sad", "crying", "scared", "shocked", "nervous", "whisper", "evil", "serious"]
NARRATOR = "narrator"
EPISODES_PER_WEEK = 6
MINUTES = (2, 5, 15, 18, 20)  # presets in the UI
MIN_MINUTES, MAX_MINUTES = 2, 30


def scene_range(minutes: int) -> tuple[int, int]:
    """How many scenes an episode of this length should have (2 min → 2–4, 15 → 9–14, 20 → 12–18)."""
    lo = min(16, max(2, round(minutes * 0.6)))
    return lo, max(lo + 2, min(18, round(minutes * 0.9)))

_MOOD_OF = {
    "angry": "angry", "rude": "angry", "shout": "angry", "annoyed": "angry", "evil": "angry",
    "happy": "happy", "laugh": "happy", "excited": "happy", "romantic": "happy", "teasing": "happy",
    "proud": "happy", "sarcastic": "happy",
    "sad": "upset", "crying": "upset", "scared": "upset", "shocked": "upset", "nervous": "upset",
}
_PACE_OF = {
    "angry": 1.08, "shout": 1.1, "rude": 1.05, "annoyed": 1.04, "excited": 1.08, "happy": 1.04, "laugh": 1.04,
    "teasing": 1.03, "scared": 1.1, "shocked": 1.06, "nervous": 1.07, "romantic": 0.92, "sad": 0.9,
    "crying": 0.88, "whisper": 0.9, "evil": 0.94, "serious": 0.97,
}
_MOOD_PROMPT = {
    "calm": "calm natural expression",
    "happy": "warm happy smile",
    "angry": "angry furious expression, frowning",
    "upset": "frightened and upset expression, wide worried eyes",
}

# Sarvam voices (bulbul v3 names) for characters; narrators use v4 narration personas.
_MALE = {
    # Sarvam's recommended Telugu voices first (best-practices guide), then the rest.
    "te": ["shubh", "ratan", "rohan", "mani", "rehan", "ashutosh", "varun", "kabir", "aditya", "anand", "gokul", "vijay"],
    "en": ["shubh", "kabir", "aditya", "rahul", "varun", "rohan", "mani", "dev", "amit", "anand", "gokul", "tarun"],
}
_FEMALE = {
    "te": ["neha", "priya", "ishita", "pooja", "ritu", "roopa", "shreya", "kavya", "kavitha", "simran"],
    "en": ["ishita", "priya", "simran", "tanya", "shreya", "neha", "kavya", "ritu", "roopa", "pooja"],
}
_NARRATOR_VOICE = {"te": {"model": "bulbul:v4-flash", "id": "tarun_te_narration"},
                   "en": {"model": "bulbul:v4-flash", "id": "shubh_en_narration"}}

END_LINE = {
    "te": "ఈ కథ తర్వాత ఏమైంది? రేపు next episode లో చూద్దాం. ఈ series నచ్చితే subscribe చేసి, bell icon నొక్కండి!",
    "en": "What happens next? Find out in tomorrow's episode. If you love this series, subscribe and hit the bell!",
}
EPISODE_LABEL = {"te": "ఎపిసోడ్", "en": "Episode"}


def lang_key(language: str | None) -> str:
    return "en" if (language or "").startswith("en") else "te"


def mood_of(emotion: str | None) -> str:
    return _MOOD_OF.get((emotion or "").lower().strip(), "calm")


def pace_of(emotion: str | None) -> float:
    return _PACE_OF.get((emotion or "").lower().strip(), 1.0)


def char_id(name: str, taken: set[str]) -> str:
    base = re.sub(r"[^a-z0-9]+", "", (name or "").lower())[:16] or "char"
    cid, n = base, 2
    while cid in taken or cid == NARRATOR:
        cid, n = f"{base}{n}", n + 1
    return cid


# ------------------------------------------------------------------ bible

def load_bible(raw) -> dict:
    try:
        b = json.loads(raw) if isinstance(raw, str) else dict(raw or {})
    except Exception:
        b = {}
    b.setdefault("characters", [])
    b.setdefault("places", {})
    b.setdefault("weeks", [])
    b.setdefault("summaries", {})
    return b


def dump_bible(b: dict) -> str:
    return json.dumps(b, ensure_ascii=False)


def assign_voices(characters: list[dict], language: str) -> None:
    """Give every character a distinct voice that fits gender/age/role (keeps chosen ones)."""
    lk = lang_key(language)
    used = {c["voice"]["id"] for c in characters if isinstance(c.get("voice"), dict) and c["voice"].get("id")}
    for c in characters:
        if isinstance(c.get("voice"), dict) and c["voice"].get("id"):
            continue
        female = str(c.get("gender") or "").lower().startswith("f")
        age = int(c.get("age") or 30)
        role = str(c.get("role") or "")
        if age < 14:
            prefs = ["suhani"] if female else ["aayan"]
        elif female:
            prefs = (["roopa", "kavitha"] if age >= 50 else []) + _FEMALE[lk]
        else:
            prefs = (["varun", "kabir"] if role == "villain" else []) + (
                ["anand", "gokul"] if age >= 50 else []) + (["aditya", "rohan"] if role == "comic" else []) + _MALE[lk]
        pick = next((v for v in prefs if v not in used), prefs[0])
        used.add(pick)
        c["voice"] = {"model": "bulbul:v3", "id": pick}


def voice_options(language: str) -> list[dict]:
    """Voices a character can be given in this language (for the picker)."""
    lk = lang_key(language)
    out = [{"id": v, "gender": "male"} for v in _MALE[lk]] + [{"id": v, "gender": "female"} for v in _FEMALE[lk]]
    seen = {o["id"] for o in out}
    for v, g in (("roopa", "female"), ("kavitha", "female"), ("aayan", "boy"), ("suhani", "girl")):
        if v not in seen:
            out.append({"id": v, "gender": g})
    return out


def narrator_voice(language: str) -> dict:
    return dict(_NARRATOR_VOICE[lang_key(language)])


def bible_from_spec(spec: dict, language: str, genres: list[str]) -> dict:
    """Claude's SeriesBible -> stored bible (ids, voices, seeds)."""
    taken: set[str] = set()
    chars = []
    for i, c in enumerate(spec.get("characters") or []):
        cid = char_id(c.get("id") or c.get("name") or f"c{i}", taken)
        taken.add(cid)
        chars.append({
            "id": cid, "name": str(c.get("name") or cid)[:40], "role": str(c.get("role") or "support")[:20],
            "gender": "female" if str(c.get("gender") or "").lower().startswith("f") else "male",
            "age": max(5, min(90, int(c.get("age") or 30))), "look": str(c.get("look") or "")[:400],
            "personality": str(c.get("personality") or "")[:300], "speech_style": str(c.get("speech_style") or "")[:300],
            "seed": 1000 + i * 7919, "portraits": {},
        })
    assign_voices(chars, language)
    week = [_plan(p, i + 1) for i, p in enumerate(spec.get("episodes") or [])][:EPISODES_PER_WEEK]
    return {
        "title": str(spec.get("title") or "Untitled series")[:120], "tagline": str(spec.get("tagline") or "")[:200],
        "logline": str(spec.get("logline") or "")[:800], "setting": str(spec.get("setting") or "")[:400],
        "tone": str(spec.get("tone") or "")[:300], "genres": genres, "season_arc": str(spec.get("season_arc") or "")[:1500],
        "poster_prompt": str(spec.get("poster_prompt") or "")[:500], "characters": chars, "places": {},
        "weeks": [week] if week else [], "summaries": {},
    }


def _plan(p: dict, n: int) -> dict:
    return {"episode": int(p.get("episode") or n), "title": str(p.get("title") or f"Episode {n}")[:120],
            "plot": str(p.get("plot") or "")[:1200], "cliffhanger": str(p.get("cliffhanger") or "")[:400]}


def episode_plan(bible: dict, n: int) -> dict | None:
    for week in bible.get("weeks") or []:
        for p in week:
            if p.get("episode") == n:
                return p
    return None


def find_char(bible: dict, cid: str) -> dict | None:
    return next((c for c in bible.get("characters") or [] if c["id"] == cid), None)


def portrait_prompt(c: dict, mood: str, language: str, genres: list[str]) -> str:
    people = "Telugu Indian" if lang_key(language) == "te" else "American or British"
    gender = "woman" if c.get("gender") == "female" else "man"
    if int(c.get("age") or 30) < 14:
        gender = "girl" if c.get("gender") == "female" else "boy"
    return (f"cinematic semi-realistic digital painting portrait of a {c.get('age')} year old {people} {gender}, "
            f"{c.get('look') or ''}, {_MOOD_PROMPT.get(mood, '')}, head and shoulders, facing the viewer, "
            f"soft dramatic lighting, plain dark background, web series character poster style, "
            f"no text, no letters, no watermark")


def background_prompt(place_prompt: str, genres: list[str]) -> str:
    mood = ", ".join(genres[:2]).lower() or "drama"
    return (f"cinematic wide establishing shot, {place_prompt}, {mood} web series mood lighting, highly detailed "
            f"digital painting, 16:9, no people, no text, no letters, no watermark")


# ---------------------------------------------------------- episode lesson

def story_lesson(bible: dict, script: dict, episode: int, language: str, series_id: int) -> dict:
    """Claude's EpisodeScript -> lesson JSON (format story, theme pictures)."""
    lk = lang_key(language)
    ids = {c["id"] for c in bible.get("characters") or []}
    names = {c["name"].lower(): c["id"] for c in bible.get("characters") or []}
    places = bible.get("places") or {}
    slides = [{"type": "title", "title": bible.get("title") or "", "say": str(script.get("cold_open") or "").strip(),
               "items": []}]
    for sc in script.get("scenes") or []:
        items = []
        for ln in sc.get("lines") or []:
            say = " ".join(str(ln.get("say") or "").split())
            if not say:
                continue
            cid = str(ln.get("char") or "").strip().lower()
            cid = cid if cid in ids else names.get(cid, NARRATOR)
            emo = str(ln.get("emotion") or "calm").lower().strip()
            emo = emo if emo in EMOTIONS else "calm"
            clean = strip_tags(say)
            if not clean:
                continue
            item = {"kind": "text", "show": clean[:300], "note": "", "say": clean, "char": cid, "emotion": emo}
            if cid != NARRATOR:
                item["tts"] = acted_text(say, emo)
            items.append(item)
        if not items:
            continue
        place = " ".join(str(sc.get("place") or "").split())[:80] or "Somewhere"
        slide = {"type": "points", "title": place, "say": "", "items": items,
                 "bg": str(sc.get("place_prompt") or place)[:400]}
        if str(sc.get("blocking") or "").strip():
            slide["blocking"] = " ".join(str(sc["blocking"]).split())[:500]
        if places.get(place):
            slide["bg_url"] = places[place]
        slides.append(slide)
    if len(slides) > 1:
        slides[-1]["items"].append({"kind": "text", "show": END_LINE[lk], "note": "", "say": END_LINE[lk],
                                    "char": NARRATOR, "emotion": "calm"})
    return {
        "format": "story", "theme": "pictures", "language": language, "series_id": series_id, "episode": episode,
        "episode_title": str(script.get("title") or "")[:120], "thumb": {"title": str(script.get("thumb_text") or "")[:60], "tag": ""},
        "title": bible.get("title") or "", "subject": "Web series", "class_name": "", "slides": slides,
    }


def story_units(lesson: dict) -> list[dict]:
    """One scene per spoken unit: the episode card's cold open, then every line."""
    out = []
    for si, sl in enumerate(lesson.get("slides") or []):
        if sl.get("say"):
            out.append({"slide": si, "reveal": 0, "narration": sl["say"], "char": NARRATOR, "emotion": "serious",
                        "show": sl.get("title") or ""})
        for ri, it in enumerate(sl.get("items") or []):
            out.append({"slide": si, "reveal": ri + 1, "narration": it["say"], "char": it.get("char") or NARRATOR,
                        "emotion": it.get("emotion") or "calm", "show": it.get("show") or "",
                        "tts": it.get("tts") or ""})
    return out


def unit_voice(bible: dict, unit: dict, language: str) -> dict:
    c = find_char(bible, unit.get("char") or "")
    if c and isinstance(c.get("voice"), dict) and c["voice"].get("id"):
        v = dict(c["voice"])
    else:
        nv = bible.get("narrator_voice")
        v = dict(nv) if isinstance(nv, dict) and nv.get("id") else narrator_voice(language)
    if is_elevenlabs(v.get("model")):
        v["pace"] = 1.0  # ElevenLabs acts the emotion from the audio tags
    else:
        v["pace"] = pace_of(unit.get("emotion")) if c else 0.97
    return v


# ------------------------------------------------------------ ElevenLabs cast

def _el_score(v: dict, female: bool, age: int, role: str) -> float:
    g = v.get("gender") or ""
    if g and (g.startswith("f") != female):
        return -100.0
    s = 0.0 if g else -5.0
    va = v.get("age") or ""
    want = "old" if age >= 50 else ("young" if age < 30 else "middle")
    if va:
        s += 3.0 if want in va else (1.0 if want == "middle" else -1.0)
    use = (v.get("use") or "") + " " + (v.get("name") or "").lower()
    if role == "villain" and any(w in use for w in ("deep", "dark", "villain", "gravel", "menac", "intense")):
        s += 2.0
    if any(w in use for w in ("character", "conversational", "narrative", "story", "animation")):
        s += 1.0
    if any(w in use for w in ("news", "meditation", "asmr")):
        s -= 2.0
    return s


def assign_elevenlabs_voices(bible: dict, voices: list[dict]) -> None:
    """Give every character (and the narrator) a distinct ElevenLabs voice that
    fits gender, age and role — from the voices in the user's account."""
    model = PROVIDER_PREFIX + (settings_el_model())
    used: set[str] = set()
    for c in bible.get("characters") or []:
        female = str(c.get("gender") or "").startswith("f")
        ranked = sorted(voices, key=lambda v: -_el_score(v, female, int(c.get("age") or 30), c.get("role") or ""))
        pick = next((v for v in ranked if v["id"] not in used and _el_score(v, female, 30, "") > -50), None) \
            or next((v for v in ranked if _el_score(v, female, 30, "") > -50), None) or (ranked[0] if ranked else None)
        if pick:
            used.add(pick["id"])
            c["voice"] = {"model": model, "id": pick["id"], "name": pick["name"]}
    narr = sorted((v for v in voices if v["id"] not in used),
                  key=lambda v: -(_el_score(v, False, 40, "") + (3 if "narrat" in (v.get("use") or "") else 0)))
    if narr or voices:
        v = (narr or voices)[0]
        bible["narrator_voice"] = {"model": model, "id": v["id"], "name": v["name"]}


def settings_el_model() -> str:
    from app.config import settings

    return settings.ELEVENLABS_MODEL or "eleven_v3"


def use_sarvam_voices(bible: dict, language: str) -> None:
    """Back to Sarvam: fresh fitting voices, Sarvam narrator."""
    for c in bible.get("characters") or []:
        if isinstance(c.get("voice"), dict) and is_elevenlabs(c["voice"].get("model")):
            c.pop("voice", None)
    assign_voices(bible.get("characters") or [], language)
    bible.pop("narrator_voice", None)


def scene_pair(lesson: dict, si: int, rv: int) -> tuple[str | None, str | None]:
    """(speaker, other) character ids on screen for a line: the other = the
    last different character who spoke before in this scene (else the next)."""
    items = lesson["slides"][si].get("items") or []
    if not (0 < rv <= len(items)):
        return None, None
    me = items[rv - 1].get("char")
    me = None if me == NARRATOR else me
    others = [it.get("char") for it in items[: rv - 1][::-1] + items[rv:] if it.get("char") not in (None, NARRATOR, me)]
    return me, (others[0] if others else None)


def side_of(lesson: dict, si: int, cid: str | None) -> str:
    """Characters keep their side for a whole scene: first to speak = left."""
    order = []
    for it in lesson["slides"][si].get("items") or []:
        c = it.get("char")
        if c and c != NARRATOR and c not in order:
            order.append(c)
    return "left" if not order or cid not in order or order.index(cid) % 2 == 0 else "right"


# ----------------------------------------------------------------- drawing

_NAME_COLORS = [(255, 214, 0), (79, 195, 247), (255, 138, 128), (174, 213, 129), (206, 147, 216), (255, 183, 77),
                (128, 203, 196)]


def name_color(bible: dict, cid: str | None) -> tuple:
    ids = [c["id"] for c in bible.get("characters") or []]
    return _NAME_COLORS[ids.index(cid) % len(_NAME_COLORS)] if cid in ids else (230, 230, 230)


def _portrait_card(img, portrait: bytes | None, name: str, x: int, y: int, w: int, h: int, active: bool, color):
    from PIL import Image, ImageDraw, ImageEnhance, ImageOps

    from app.services.picture_scenes import _line_sprite

    card = Image.new("RGBA", (w, h), (20, 22, 34, 255))
    if portrait:
        try:
            pic = ImageOps.fit(Image.open(io.BytesIO(portrait)).convert("RGB"), (w, h), Image.LANCZOS,
                               centering=(0.5, 0.3)).convert("RGBA")
            card = pic
        except Exception:
            pass
    if not active:
        card = ImageEnhance.Brightness(card).enhance(0.45)
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=28, fill=255)
    img.paste(card, (x, y), mask)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([x, y, x + w - 1, y + h - 1], radius=28, outline=(color + (255,)) if active else (90, 90, 110, 255),
                        width=8 if active else 3)
    s = _line_sprite(name, 44 if active else 36, color if active else (200, 200, 210), 0)
    if s is not None:
        bw = s.width + 36
        bx, by = x + (w - bw) // 2, y + h - s.height - 30
        d.rounded_rectangle([bx, by - 8, bx + bw, by + s.height + 10], radius=16, fill=(0, 0, 0, 200))
        img.alpha_composite(s, (bx + 18, by))


def _subtitle(img, name: str | None, text: str, color, narrator: bool):
    from app.services.picture_scenes import _card, _line_sprite, _wrap

    sprites, _ = _wrap(text, 50, W - 360, 3, heavy=not narrator)
    head = _line_sprite(name, 40, color, 0) if name else None
    h = sum(s.height for s in sprites) + 8 * max(0, len(sprites) - 1) + ((head.height + 10) if head else 0)
    w = max([s.width for s in sprites] + [head.width if head else 0] + [200])
    y1 = H - 46
    y0 = y1 - h - 44
    _card(img, ((W - w) // 2 - 40, y0, (W + w) // 2 + 40, y1), radius=24, fill=(0, 0, 0, 185))
    y = y0 + 22
    if head:
        img.alpha_composite(head, ((W - w) // 2, y))
        y += head.height + 10
    for s in sprites:
        img.alpha_composite(s, ((W - s.width) // 2, y))
        y += s.height + 8


def _episode_card(img, bible: dict, lesson: dict, language: str):
    from PIL import ImageDraw

    from app.services.facts_thumb import RED
    from app.services.picture_scenes import YELLOW, _card, _line_sprite, _split

    _card(img, (0, 0, W, H), radius=0, fill=(0, 0, 0, 120))
    title = bible.get("title") or lesson.get("title") or ""
    sprites = [s for s in (_line_sprite(ln, 120, YELLOW, 9) for ln in _split(title)) if s is not None]
    total = sum(s.height for s in sprites) + 14 * max(0, len(sprites) - 1)
    y = (H - total) // 2 - 60
    for s in sprites:
        if s.width > W - 160:
            k = (W - 160) / s.width
            s = s.resize((int(s.width * k), int(s.height * k)))
        img.alpha_composite(s, ((W - s.width) // 2, y))
        y += s.height + 14
    ep = f"{EPISODE_LABEL[lang_key(language)]} {lesson.get('episode') or ''}"
    sub = lesson.get("episode_title") or ""
    pill = _line_sprite(ep, 56, (255, 255, 255), 0)
    if pill is not None:
        d = ImageDraw.Draw(img)
        px = (W - pill.width) // 2
        d.rounded_rectangle([px - 34, y + 20, px + pill.width + 34, y + 20 + pill.height + 28], radius=20,
                            fill=RED + (255,), outline=(255, 255, 255, 255), width=4)
        img.alpha_composite(pill, (px, y + 34))
        y += pill.height + 70
    if sub:
        s = _line_sprite(sub, 60, (255, 255, 255), 5)
        if s is not None:
            img.alpha_composite(s, ((W - s.width) // 2, y + 10))


def story_overlay_png(bible: dict, lesson: dict, si: int, rv: int, portraits: dict[str, bytes],
                      language: str, subtitle_only: bool = False) -> bytes:
    """Transparent 1920x1080 drama-card overlay for one line.
    portraits: {"<char id>:<mood>": image bytes}. subtitle_only: the actors are
    on screen (talking video), so only the name + subtitle are drawn."""
    from PIL import Image

    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sl = lesson["slides"][si]
    if sl.get("type") == "title":
        _episode_card(img, bible, lesson, language)
    elif subtitle_only:
        items = sl.get("items") or []
        it = items[rv - 1] if 0 < rv <= len(items) else {}
        me = it.get("char") if it.get("char") != NARRATOR else None
        c = find_char(bible, me) if me else None
        _subtitle(img, c["name"] if c else None, it.get("show") or it.get("say") or "", name_color(bible, me),
                  narrator=c is None)
    else:
        items = sl.get("items") or []
        it = items[rv - 1] if 0 < rv <= len(items) else {}
        me, other = scene_pair(lesson, si, rv)
        cw, ch = 440, 560
        top = 150
        if other:
            oc = find_char(bible, other)
            if oc:
                side = side_of(lesson, si, other)
                x = 90 if side == "left" else W - 90 - cw + 40
                _portrait_card(img, portraits.get(f"{other}:calm"), oc["name"], x, top + 40, cw - 40, ch - 50,
                               False, name_color(bible, other))
        if me:
            mc = find_char(bible, me)
            if mc:
                side = side_of(lesson, si, me)
                x = 70 if side == "left" else W - 70 - cw
                mood = mood_of(it.get("emotion"))
                pic = portraits.get(f"{me}:{mood}") or portraits.get(f"{me}:calm")
                _portrait_card(img, pic, mc["name"], x, top, cw, ch, True, name_color(bible, me))
        c = find_char(bible, me) if me else None
        _subtitle(img, c["name"] if c else None, it.get("show") or it.get("say") or "", name_color(bible, me),
                  narrator=c is None)
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


def episode_thumbnail(bible: dict, lesson: dict, poster: bytes | None, portraits: dict[str, bytes],
                      language: str, movie: bool = False) -> bytes:
    """1280x720 thumbnail: poster background, hero + second lead portraits, big text."""
    from PIL import Image, ImageDraw, ImageEnhance, ImageOps

    from app.services.facts_thumb import RED
    from app.services.picture_scenes import YELLOW, _line_sprite, _split

    TW, TH = 1280, 720
    if poster:
        try:
            base = ImageOps.fit(Image.open(io.BytesIO(poster)).convert("RGB"), (TW, TH), Image.LANCZOS).convert("RGBA")
            base = ImageEnhance.Brightness(base).enhance(0.7)
        except Exception:
            base = Image.new("RGBA", (TW, TH), (25, 20, 50, 255))
    else:
        base = Image.new("RGBA", (TW, TH), (25, 20, 50, 255))
    chars = bible.get("characters") or []
    leads = [c for c in chars if c.get("role") in ("hero", "heroine")] + [c for c in chars if c.get("role") == "villain"]
    leads = (leads + chars)[:2]
    mood_for = {"hero": "angry", "heroine": "upset", "villain": "angry"}
    for i, c in enumerate(leads):
        mood = mood_for.get(c.get("role"), "calm")
        pic = portraits.get(f"{c['id']}:{mood}") or portraits.get(f"{c['id']}:calm")
        if not pic:
            continue
        try:
            p = ImageOps.fit(Image.open(io.BytesIO(pic)).convert("RGB"), (440, 600), Image.LANCZOS,
                             centering=(0.5, 0.25)).convert("RGBA")
        except Exception:
            continue
        mask = Image.new("L", p.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, p.width - 1, p.height - 1], radius=30, fill=255)
        x = 30 if i == 0 else TW - 30 - p.width
        base.paste(p, (x, 30), mask)
        ImageDraw.Draw(base).rounded_rectangle([x, 30, x + p.width - 1, 30 + p.height - 1], radius=30,
                                               outline=YELLOW + (255,), width=6)
    d = ImageDraw.Draw(base)
    label = ("FULL MOVIE" if lang_key(language) == "en" else "Full Movie") if movie else \
        f"{EPISODE_LABEL[lang_key(language)]} {lesson.get('episode') or ''}"
    pill = _line_sprite(label, 44, (255, 255, 255), 0)
    if pill is not None:
        px = (TW - pill.width) // 2
        d.rounded_rectangle([px - 26, 28, px + pill.width + 26, 28 + pill.height + 22], radius=18, fill=RED + (255,),
                            outline=(255, 255, 255, 255), width=4)
        base.alpha_composite(pill, (px, 39))
    # Big headline along the bottom, over the bodies — faces (upper part) stay clear.
    text = ((lesson.get("thumb") or {}).get("title") or bible.get("title") or "") if not movie else (bible.get("title") or "")
    sprites = []
    for ln in _split(text)[:2]:
        s = _line_sprite(ln.upper() if ln.isascii() else ln, 100, YELLOW, 9)
        if s is None:
            continue
        if s.width > TW - 80:
            k = (TW - 80) / s.width
            s = s.resize((int(s.width * k), int(s.height * k)))
        sprites.append(s)
    if sprites:
        block = sum(s.height for s in sprites) + 8 * (len(sprites) - 1)
        y = TH - 34 - block
        shade = Image.new("RGBA", (TW, TH - y + 40), (0, 0, 0, 0))
        sd = ImageDraw.Draw(shade)
        for i in range(shade.height):
            sd.line([(0, i), (TW, i)], fill=(0, 0, 0, min(190, int(190 * i / 60))))
        base.alpha_composite(shade, (0, y - 40))
        for s in sprites:
            base.alpha_composite(s, ((TW - s.width) // 2, y))
            y += s.height + 8
    out = io.BytesIO()
    base.convert("RGB").save(out, "JPEG", quality=90)
    return out.getvalue()


def movie_chapters(parts: list[tuple[int, str, float]], language: str) -> str:
    """[(episode, title, seconds)] -> YouTube chapter lines."""
    from app.services.lesson_slides import _fmt_ts

    lines, t = [], 0.0
    for n, title, secs in parts:
        lines.append(f"{_fmt_ts(t)} {EPISODE_LABEL[lang_key(language)]} {n}" + (f" — {title}" if title else ""))
        t += max(0.0, secs)
    return "\n".join(lines)


# ------------------------------------------------------------ talking video

_ADVERB = {
    "angry": "angrily, frowning", "rude": "rudely, with attitude", "shout": "shouting, very agitated",
    "annoyed": "irritated", "happy": "happily, smiling", "laugh": "laughing", "excited": "excitedly",
    "romantic": "softly and lovingly, gentle smile", "teasing": "teasingly, playful smile", "proud": "proudly",
    "sarcastic": "sarcastically, smirking", "sad": "sadly, eyes down", "crying": "crying, tearful",
    "scared": "fearfully, eyes wide", "shocked": "in shock", "nervous": "nervously, fidgeting",
    "whisper": "in a whisper, leaning in", "evil": "menacingly, cold stare", "serious": "seriously",
}


def shot_prompt(bible: dict, c: dict, slide: dict, language: str) -> str:
    """Instruction for an image-editing model: put the person from the portrait
    into this scene, doing what the blocking says, as a real TV-serial frame."""
    te = lang_key(language) == "te"
    where = slide.get("bg") or slide.get("title") or "a room"
    blocking = slide.get("blocking") or ""
    show = (f"Telugu TV serial in {bible.get('setting') or 'Andhra Pradesh / Telangana'}" if te
            else f"American / British TV drama set in {bible.get('setting') or 'the USA'}")
    return (f"Place this exact person — {c.get('name')}, {c.get('look') or ''} — into a new photo. Keep the face, "
            f"hair, skin tone and identity exactly the same. Scene: {where}. "
            + (f"Stage directions: {blocking} Show only {c.get('name')} doing their part. " if blocking else "")
            + f"Photorealistic cinematic film still from a {show}, medium shot from the chest up, natural lighting, "
              "realistic everyday clothes and props, the person looks slightly off-camera as if talking to someone, "
              "mouth closed, 16:9, no text, no watermark.")[:1800]


def talk_prompt(c: dict | None, emotion: str | None) -> str:
    how = _ADVERB.get((emotion or "").lower().strip(), "naturally")
    return (f"The person speaks {how}, like a real actor in a TV drama: natural head movements, blinking, "
            "facial expressions and small hand gestures that match the words. Keep the background still.")


def series_payload(s, bible: dict) -> dict:
    return {
        "id": s.id, "channel_id": s.channel_id, "title": bible.get("title") or s.title, "language": s.language,
        "genres": [g for g in (s.genres or "").split(",") if g], "idea": s.idea or "",
        "episode_minutes": s.episode_minutes, "status": s.status, "job_id": s.job_id,
        "tagline": bible.get("tagline") or "", "logline": bible.get("logline") or "",
        "setting": bible.get("setting") or "", "season_arc": bible.get("season_arc") or "",
        "poster_url": bible.get("poster_url"), "error": bible.get("error"),
        "characters": [{k: c.get(k) for k in ("id", "name", "role", "gender", "age", "look", "personality",
                                               "speech_style", "voice", "portraits")}
                       for c in bible.get("characters") or []],
        "weeks": bible.get("weeks") or [], "places": len(bible.get("places") or {}),
        "voice_provider": bible.get("voice_provider") or "sarvam", "talking": bool(bible.get("talking")),
        "narrator_voice": bible.get("narrator_voice"),
    }


async def story_thumbnail(session, video, storage) -> bytes | None:
    """Episode thumbnail from the series poster + lead portraits (None if not a story)."""
    from app.models import Series
    from app.services.lesson_slides import normalize_lesson

    try:
        lesson = normalize_lesson(video.lesson)
    except Exception:
        return None
    if lesson.get("format") != "story":
        return None
    series = await session.get(Series, video.series_id or lesson.get("series_id") or 0)
    if series is None:
        return None
    bible = load_bible(series.bible)

    def read(url):
        try:
            return storage.read_bytes(url.split("/files/", 1)[-1] if "/files/" in url else url.lstrip("/"))
        except Exception:
            return None

    poster = read(bible["poster_url"]) if bible.get("poster_url") else None
    portraits = {}
    for c in bible.get("characters") or []:
        for mood, url in (c.get("portraits") or {}).items():
            if c.get("role") in ("hero", "heroine", "villain") or len(portraits) < 4:
                data = read(url)
                if data:
                    portraits[f"{c['id']}:{mood}"] = data
    return episode_thumbnail(bible, lesson, poster, portraits, series.language)
