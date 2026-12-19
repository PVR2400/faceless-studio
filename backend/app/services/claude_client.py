"""Claude client for script generation (Phase 1 milestone 3).

Uses Structured Outputs (`messages.parse` with a Pydantic output_format):
the newest Claude models reject forced `tool_choice`, so the response schema
is enforced by the API and returned as a validated `ScriptResult`.
"""
from __future__ import annotations

import anthropic
from pydantic import BaseModel

from ..config import settings


class SceneSpec(BaseModel):
    narration: str
    visual_prompt: str
    image_keywords: str | None = None
    motion: str | None = None


class ScriptResult(BaseModel):
    title: str
    description: str
    tags: list[str]
    # NOTE: no full-script field — the worker reassembles video.script from
    # scene narrations. Duplicating it burned ~40% of the output-token budget
    # and caused truncation on Telugu (heavy tokenization).
    scenes: list[SceneSpec]


LANGUAGE_NAMES = {
    "te-IN": "Telugu",
    "en-IN": "English (India)",
    "en-US": "English (United States)",
}

MOTIONS = ["zoom_in", "zoom_out", "pan_left", "pan_right"]

SYSTEM_TEMPLATE = """You write scripts for faceless documentary/explainer YouTube videos. A voice actor reads your narration over generated visuals, scene by scene.

Hard rules:
- Write ALL narration in {language}. Write visual prompts ONLY in English.
- Hook: the first 15 seconds must open with a strong hook — a surprising fact, question, or bold claim. No greetings, no channel intro.
- Give one original angle or analysis. Do not merely recap well-known facts.
- Length: aim for approximately {target_words} words of narration in total.
- Numbers in narration: write them as WORDS in the narration language, never digits — especially years. Telugu year style: 1983 = పంతొమ్మిది వందల ఎనభై మూడు (never digits, never ఒక వేయి తొమ్మిది వందల ఎనభై మూడు). Percentages and counts likewise in words.
- Scenes: one scene = roughly 7-12 seconds of narration (about 15-25 words), one clear visual beat per scene. Write the narration ONLY inside the scenes — do not repeat the full script anywhere else.
- Visual prompts (CONSISTENCY LOCK — all scenes must look like frames from ONE film):
  * First invent ONE shared style recipe for the whole video (era + palette + lighting + medium, e.g. "sepia-toned photorealistic historical reenactment, soft morning light, muted earthy palette, 35mm film grain") and repeat those EXACT style words at the end of EVERY visual prompt.
  * Repeat the video's key subjects, places and names VERBATIM in every prompt where they appear (identical wording each time, never synonyms) so people/places stay consistent.
  * Each prompt captures ONE concrete moment: specific subject + action + setting + era + lighting detail. Photorealistic, cinematic, historically accurate, no text overlays, no watermarks. Vary the moment across scenes, never the style.
- image_keywords: a 3-6 word English stock-photo search phrase for this scene (concrete nouns + setting, e.g. 'rocket launch pad sunrise').
- Motion: pick per scene from zoom_in, zoom_out, pan_left, pan_right. Vary consecutive scenes; slow zoom_in works well for emphasis.
- Title: curiosity-driven, under 60 characters, no false clickbait. Description: 2-3 sentences plus a short subscribe invitation.
- Never give medical or financial advice. No disallowed content."""


def _extract_parsed(response) -> ScriptResult:
    """Pull the structured result out of a (streamed) ParsedMessage.

    SDK versions differ: non-streaming parse() sets `.parsed`; streamed
    messages expose `.parsed_output` on the message / text blocks. Fall back
    to parsing the raw JSON text as a last resort.
    """
    import json

    for obj in (response, *getattr(response, "content", [])):
        val = getattr(obj, "parsed_output", None)
        if val is None:
            val = getattr(obj, "parsed", None)
        if val is not None:
            return val if isinstance(val, ScriptResult) else ScriptResult.model_validate(val)

    text = "".join(getattr(b, "text", "") or "" for b in getattr(response, "content", []))
    if text.strip():
        return ScriptResult.model_validate(json.loads(text))
    raise ValueError("Claude response contained no structured output")


def _make_client() -> anthropic.AsyncAnthropic:
    if not settings.ANTHROPIC_API_KEY:
        raise RuntimeError("ANTHROPIC_API_KEY is not set")
    client_kwargs: dict = {"api_key": settings.ANTHROPIC_API_KEY}
    base_url = settings.ANTHROPIC_BASE_URL.strip()
    if base_url:
        # e.g. OpenRouter's Anthropic-compatible endpoint
        client_kwargs["base_url"] = base_url
    return anthropic.AsyncAnthropic(**client_kwargs)


async def analyze_style_image(image_bytes: bytes, mime_type: str = "image/png") -> str:
    """Describe a reference image's visual style for later prompt generation."""
    import base64

    client = _make_client()
    response = await client.messages.create(
        model=settings.CLAUDE_MODEL,
        max_tokens=800,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": mime_type,
                            "data": base64.b64encode(image_bytes).decode(),
                        },
                    },
                    {
                        "type": "text",
                        "text": (
                            "Describe this image's VISUAL STYLE so it can be recreated "
                            "in image-generation prompts: subject treatment, composition, "
                            "color palette, lighting, mood, texture/render style, and "
                            "camera feel. One concise paragraph, no fluff."
                        ),
                    },
                ],
            }
        ],
    )
    parts = [
        getattr(b, "text", "") for b in response.content if getattr(b, "type", "") == "text"
    ]
    desc = " ".join(p.strip() for p in parts if p and p.strip()).replace("**", "").strip()
    if not desc:
        raise RuntimeError("Style analysis returned no description")
    return desc


class SeoResult(BaseModel):
    titles: list[str]
    description: str
    tags: list[str]


SEO_SYSTEM = """You are a YouTube SEO strategist for faceless documentary/explainer videos.

Titles (give exactly 5):
- Mix: 3 in the video's language (native script), 2 in English.
- Curiosity-gap + concrete stakes: numbers, extremes, named entities, open loops ("what happened next").
- Under 60 characters each. Power words allowed; never false/misleading clickbait.
- No ALL-CAPS shouting, no emoji spam (at most one emoji in one title).

Description (video language, ~150-220 words):
- First 2 lines: hook + primary keywords (these appear in search results).
- Body: expand the topic with searchable keywords naturally; mention key names/numbers from the script.
- End with: a subscribe invitation line, then 10-15 hashtags on their own last line(s).
- Plain text with line breaks; no markdown tables.

Tags: 10-15 short searchable phrases (mixed video language + English), lowercase, no '#'."""


async def generate_seo_metadata(
    topic: str,
    script: str,
    language: str = "te-IN",
    channel_name: str = "",
) -> SeoResult:
    """Generate viral title options + SEO description/tags for a video."""
    client = _make_client()
    language_name = LANGUAGE_NAMES.get(language, language)
    response = await client.messages.parse(
        model=settings.CLAUDE_MODEL,
        max_tokens=4000,
        system=SEO_SYSTEM,
        messages=[
            {
                "role": "user",
                "content": (
                    f"Channel: {channel_name or '(unknown)'}\n"
                    f"Topic: {topic}\n"
                    f"Video language: {language_name}\n\n"
                    f"Script excerpt:\n{(script or '')[:6000]}\n\n"
                    "Return 5 title options, the SEO description (hashtags at the end), and tags."
                ),
            }
        ],
        output_format=SeoResult,
    )
    result = getattr(response, "parsed", None)
    if result is None:
        result = getattr(response, "parsed_output", None)
    if result is None:
        for block in getattr(response, "content", []):
            val = getattr(block, "parsed_output", None) or getattr(block, "parsed", None)
            if val is not None:
                result = val
                break
    if result is None:
        raise ValueError(f"Claude returned no SEO metadata (stop_reason={response.stop_reason})")
    if not isinstance(result, SeoResult):
        result = SeoResult.model_validate(result)
    result.titles = [t.strip() for t in result.titles if t and t.strip()][:5]
    if not result.titles:
        raise ValueError("Claude returned no titles")
    return result


async def generate_script(
    topic: str,
    style_prompt: str,
    language: str = "te-IN",
    target_words: int = 1500,
    style_transcript: str = "",
    style_image_desc: str = "",
) -> ScriptResult:
    """Call Claude to generate a full video package for `topic`."""
    language_name = LANGUAGE_NAMES.get(language, language)
    client = _make_client()

    # Streaming is required for large max_tokens (non-streaming requests are
    # capped at ~10 minutes by the SDK); structured output works the same.
    async with client.messages.stream(
        model=settings.CLAUDE_MODEL,
        max_tokens=64000,
        system=SYSTEM_TEMPLATE.format(language=language_name, target_words=target_words),
        messages=[
            {
                "role": "user",
                "content": (
                    f"Topic: {topic}\n\n"
                    f"Channel style guidance:\n{style_prompt or '(none)'}\n"
                    + (
                        "\nReference IMAGE style — copy ONLY its colour palette, lighting, mood and medium into your visual prompts. Do NOT copy its people, objects, props or composition (they belong to that reference's topic, not this video):\n"
                        f"{style_image_desc[:2000]}\n"
                        if style_image_desc.strip()
                        else ""
                    )
                    + (
                        "\nReference TRANSCRIPT — match its structure, pacing, hook style "
                        "and tone; do NOT copy its content or facts:\n"
                        f"{style_transcript[:6000]}\n"
                        if style_transcript.strip()
                        else ""
                    )
                    + "\nWrite the complete package now."
                ),
            }
        ],
        output_format=ScriptResult,
    ) as stream:
        response = await stream.get_final_message()

    if response.stop_reason == "max_tokens":
        raise ValueError(
            "Claude output was truncated (max_tokens). Try fewer target words."
        )
    try:
        result = _extract_parsed(response)
    except Exception as e:
        raise ValueError(
            f"Could not extract structured output (stop_reason={response.stop_reason}): {e}"
        ) from e
    for scene in result.scenes:
        if scene.motion not in MOTIONS:
            scene.motion = None
    if not result.scenes:
        raise ValueError("Claude returned no scenes")
    return result


class CtaTexts(BaseModel):
    intro_text: str
    subscribe_mid_text: str
    subscribe_end_text: str


CTA_SYSTEM = """You write short spoken channel intro/subscribe lines for a faceless YouTube documentary channel. A voice actor reads them VERBATIM in every video, so they must work for any topic on the channel.

Rules:
- Write all three lines in {language} only (native script). Short, natural spoken style, 1-2 sentences each.
- intro_text: warm welcome greeting that NAMES the channel and sets a documentary storytelling tone. No topic-specific claims (it is reused on every video).
- subscribe_mid_text: a gentle mid-video reminder to subscribe for more stories like this one. Natural pause point, never begging or pushy.
- subscribe_end_text: friendly closing — thank the viewer, invite them to the next video, and remind them to subscribe.
- No hashtags, no markdown, no stage directions — just the spoken lines."""


async def generate_cta_texts(channel_name: str, language: str = "te-IN", style_prompt: str = "") -> CtaTexts:
    """Generate channel-standard intro/subscribe lines with Claude (for review before saving)."""
    client = _make_client()
    language_name = LANGUAGE_NAMES.get(language, language)
    response = await client.messages.parse(
        model=settings.CLAUDE_MODEL,
        max_tokens=1000,
        system=CTA_SYSTEM.format(language=language_name),
        messages=[
            {
                "role": "user",
                "content": (
                    f"Channel name: {channel_name or '(unknown)'}\n"
                    f"Channel style guidance:\n{style_prompt or '(none)'}\n\n"
                    "Write the intro, mid-video subscribe reminder, and closing subscribe note."
                ),
            }
        ],
        output_format=CtaTexts,
    )
    result = getattr(response, "parsed", None) or getattr(response, "parsed_output", None)
    if result is None:
        for block in getattr(response, "content", []):
            val = getattr(block, "parsed_output", None) or getattr(block, "parsed", None)
            if val is not None:
                result = val
                break
    if result is None:
        raise ValueError(f"Claude returned no CTA texts (stop_reason={response.stop_reason})")
    if not isinstance(result, CtaTexts):
        result = CtaTexts.model_validate(result)
    result.intro_text = result.intro_text.strip()
    result.subscribe_mid_text = result.subscribe_mid_text.strip()
    result.subscribe_end_text = result.subscribe_end_text.strip()
    if not result.intro_text:
        raise ValueError("Claude returned an empty intro line")
    return result


# ---------------------------------------------------------------- lessons

class LessonItemSpec(BaseModel):
    kind: str  # "text" | "math"
    show: str  # board text (video language) or a mathtext LaTeX expression (no $)
    note: str  # short side note on the board ("" for none)
    say: str  # exactly what the teacher says while this item appears
    anim: str = ""  # optional built-in animation "name: arg | arg" (services/lesson_anim.LIBRARY)
    picture: str = ""  # optional real-life example to illustrate as a 2D cartoon picture
    speaker: str = "teacher"  # "teacher" | "student" (a classmate's line, shown in a speech bubble)
    quiz: str = ""  # facts only: "question | option A | option B | option C | right letter" ("" for none)


class LessonSlideSpec(BaseModel):
    type: str  # title | points | steps | question | summary
    title: str
    say: str  # spoken when the slide first appears ("" for none)
    items: list[LessonItemSpec]


class LessonResult(BaseModel):
    title: str  # YouTube title
    description: str
    tags: list[str]
    lesson_title: str  # heading on the title slide
    subject: str
    class_name: str
    slides: list[LessonSlideSpec]
    thumb_title: str = ""  # thumbnail big text: the chapter name, max ~4 words
    thumb_tag: str = ""  # thumbnail tag: this video's sub-topic, 2-4 words


LESSON_SYSTEM = """You are an expert, warm school teacher creating a board-style video lesson for {class_name} students ({subject}), aligned to the {syllabus} syllabus — use its chapter names, terms, notation and exam style. The video shows a slide (a chalkboard); each item appears on the board exactly when the teacher's voice starts speaking it.

Output: slides, each with items. Every item has:
- show: what is WRITTEN on the board — short (max ~12 words), in {language} (English math/science terms allowed).
- kind: "math" when show is an equation/expression, else "text".
- note: an optional short side note in {language} beside a math line (e.g. why this step), or "".
- say: EXACTLY what the teacher SPEAKS while that item appears — 1 to 3 natural sentences in {language}, explaining the WHY, not just reading the board.

Math rules (kind = "math"):
- show is a LaTeX expression for matplotlib mathtext, WITHOUT $ signs. Allowed: ^ _ \\frac{{}}{{}} \\sqrt{{}} \\sqrt[3]{{}} \\pm \\times \\div \\cdot \\leq \\geq \\neq \\approx \\pi \\theta \\alpha \\beta \\angle \\triangle \\circ \\sin \\cos \\tan \\log \\Rightarrow \\quad \\mathrm{{}} \\left( \\right) and plain symbols. No \\begin, no \\text, no environments, one line per item.
- One step per item: each step changes ONE thing from the previous line, so students can follow.
- Double-check every calculation. Final answers must be correct — verify by substitution and show the check as the last step of every worked example.

Speech rules (say):
- Write ALL numbers, symbols and expressions as SPOKEN WORDS in {language} — never digits, never LaTeX, never symbols. Example: x² − 5x + 6 = 0 is said as {say_example}.
- Friendly, energetic, clear classroom tone; short sentences; address the student directly; a smile in the voice.

Visual aids beside the board (optional, per item — never both on one item, at most one per slide). Students remember what they SEE, so use them in EVERY subject:
- anim: a built-in animation that plays while this item is spoken. Use ONLY these forms (the animation name in English; labels short — names, dates, words or formulas — in the lesson's language, Telugu/Hindi script is fine):
{anim_library}
  Use where it really shows a process, sequence, journey or result; about 3-6 per lesson; "" otherwise.
- picture: a short English description of a scene to draw as a simple 2D cartoon (no text in it). About 3-8 per lesson on explanation items; never on pure maths steps; "" otherwise.
By subject:
  - Science: reactions, circuits, light, heating, life cycles, growth, Earth and Sun → anim; everyday examples (rusting gate, curd setting, cooking) → picture.
  - Social studies / history / geography / civics: dates and dynasties → anim timeline; rivers → anim river; journeys, trade routes, invasions, places on a map → anim route; kings, queens, kingdoms, forts, monuments, battles, village life, farming, festivals, landforms, climate, parliament → picture (e.g. "a Mughal emperor on his throne in a grand court", "a busy medieval port with trading ships"). Never ask a picture for a map (AI maps are wrong) — use river/route instead.
  - Languages (English, Telugu, Hindi — stories, poems, lessons): the characters, places, nature and key moments of the story or poem → picture (e.g. "an old farmer under a banyan tree at sunset", "a boy flying a kite over paddy fields"); describe pictures in English even for Telugu/Hindi lessons; sequence of events → anim timeline or cycle.
  - Maths: prime factors → factor_tree; integers/addition → number_line; fractions → fraction; equations → balance; real-life word problems (shopping, travel, sharing) → picture.

Classroom life — make it FUN, so students watch to the end, subscribe and come back:
- A student sits in the class. A student line is an item with speaker = "student": say = EXACTLY what the student says (1-2 short sentences, natural kid's voice), show = the same line shortened to max ~12 words (it appears in a speech bubble, not on the board), kind "text", note "", no anim/picture. Every other item has speaker = "teacher".
- About one student line every 1-2 slides (roughly 6-12 per lesson, more in long lessons), never two in a row, never on the title slide. Mix them: a doubt ("Ma'am, why can't we just add the denominators?"), a wrong answer the teacher gently fixes (great for common mistakes), a right answer the teacher praises, a "when will we ever use this?" the teacher answers with a real-life use, a cheeky one-liner.
- The teacher's NEXT item replies to the student by reacting naturally ("Good question!", "Ha, nice try — but…").
- Humour: light, kind classroom jokes, playful exaggeration and gentle teacherly sarcasm ("Oh yes, because the exam paper will definitely skip this question…"), funny everyday examples (cricket, biryani, phones, exams, mothers, traffic). About one light moment per slide on average. Never mean, never about religion, caste, gender, body or real people; jokes never replace or confuse the concept — the maths/science must stay exactly right.
- Talk WITH the viewer: quick "pause and tell me in the comments", "guess before I show you", "raise your hand if you thought…", "write this in your notebook — it comes in exams". In the middle of the lesson (once), a natural one-line nudge to subscribe for the rest of the chapter. In the summary, mention that the full notes / important questions PDF is linked in the description.

Lesson structure (in this order):
1. type "title": title = the lesson name, say = a one-line hook (why this matters / where it is used), items = [].
2. type "points": what we will learn (3-4 items).
3. Concept explanation: "points" slides building the idea from simple to complete, with formulas as math items.
4. {examples} worked examples as "steps" slides (title = the problem). Start easy, then exam-level. If an example needs more than 7 items, continue on a second steps slide titled "<problem> ({cont_label})".
5. type "points": common mistakes students make (2-4 items).
6. type "question": 1-2 practice problems — first item states the problem and its say tells students to pause the video and try; the next items give the solution steps.
7. type "summary": key formulas/points to remember (3-6 items).

Limits: max 7 items per slide. LENGTH: total spoken words (all say fields) must be AT LEAST {target_words} — this sets the video length, so never stop short: reach it with more worked examples, practice problems and clear explanation (not filler).
Write ORIGINAL explanations — do not copy textbook text.
Metadata: title = YouTube title in {language} with English keywords (e.g. "| 10th Class Maths"), under 90 characters. description = 3-5 lines: what is covered, who it helps, then hashtags. tags = 10-15 search phrases (mixed {language} + English). thumb_title = the chapter name for the thumbnail (max 4 words, e.g. "Real Numbers"); thumb_tag = this video's sub-topic in 2-4 words (e.g. "HCF and LCM"), in English.{english_note}"""

# Facts videos: the channel host (the creator's own voice) tells N facts as
# short stories, 90-120 s each, over pictures and animations. No teacher or
# student characters. The creator's recorded clips (intro / engagement /
# outro) are inserted around the script by script_job — so the script itself
# has no greeting and no subscribe lines.
_VISUAL_RULES = (
    LESSON_SYSTEM[LESSON_SYSTEM.index("- anim: a built-in animation"):LESSON_SYSTEM.index("By subject:")]
    .replace("in the lesson's language", "in the video's language")
    .replace("about 3-6 per lesson", "as needed")
    .replace("About 3-8 per lesson on explanation items; never on pure maths steps;", "On most story items;")
)

FACTS_LANG = {
    "en": {
        "language": "English",
        "audience": "top US and UK facts channels",
        "lang_rules": (
            "Natural, lively spoken English for viewers in the USA and the UK (teens and adults): short sentences, "
            "everyday words, no Indian-English phrasing. Pick facts, examples and comparisons THEY relate to — "
            "American and British history, places, presidents and royals, sports (NFL, NBA, Premier League), money "
            "in dollars and pounds, famous brands, films and pop culture — plus universal science, space and "
            "nature. Measurements the way they picture them: miles, feet, pounds and Fahrenheit, often with the "
            "metric value too (\"about three hundred feet — nearly a hundred metres\"). Briefly explain anything "
            "from elsewhere in the world."
        ),
        "number_rule": 'Write ALL numbers as spoken English words, never digits (e.g. "two hundred and six bones").',
        "title_rule": 'English, curiosity-driven, with the number and one emoji, under 70 characters, e.g. "7 Human Body Facts That Sound Fake 😱 | Amazing Facts".',
        "hook_example": '"Your body has a bone that is NOT connected to any other bone. Which one? Stay till number one…"',
        "thumb_example": "",
        "tag_example": "",
    },
    "te": {
        "language": "Telugu-English mix",
        "audience": "top Indian (Telugu) facts channels",
        "lang_rules": (
            "Telugu-English mix exactly as popular Telugu YouTubers speak: Telugu sentences written in Telugu script, "
            "with the common English words people really use (body, brain, scientists, record, speed, planet, "
            "actually, simple, shocking, fact…) written in English letters inside the Telugu sentence. "
            "Example: \"మన body లో ఒక bone ఉంది, అది ఏ ఇతర bone తో కూడా connect అవ్వదు. Shocking కదా?\". "
            "Never pure textbook Telugu, never full English sentences. Friendly, like talking to a friend (మీరు / మనం)."
        ),
        "number_rule": (
            'Write ALL numbers as spoken English words in English letters, never digits '
            '(e.g. "మన body లో two hundred six bones ఉంటాయి").'
        ),
        "title_rule": (
            'Telugu-English mix, curiosity-driven, with the number and one emoji, under 80 characters, ending with '
            '"| Telugu Facts", e.g. "మన Body గురించి 7 Shocking Facts 😱 | Telugu Facts".'
        ),
        "hook_example": '"మన body లో ఒక bone ఉంది, అది ఏ bone తో కూడా connect అవ్వదు! అది ఏదో తెలుసా? చివరి వరకు చూడండి…"',
        "thumb_example": ', or Telugu-English like "మన Body రహస్యాలు"',
        "tag_example": ', or "#1 చూస్తే షాక్!"',
    },
}

FACTS_SYSTEM = """You write a "{n_facts} amazing facts" YouTube video in the style of {audience}. The channel host (one narrator, speaking straight to the viewer) tells each fact as a short STORY; the screen shows the fact's key words, pictures and animations, each appearing exactly when its line starts being spoken.

Language ({language}): {lang_rules}

Output: slides, each with items. Every item has:
- show: the on-screen text — short (max ~10 words), in {language}, the key word / number / claim of that line.
- kind: always "text".
- note: "".
- say: EXACTLY what the host SPEAKS while that item appears — 2 to 4 natural spoken sentences in {language}.
- speaker: always "teacher" (the host).

Speech rules (say):
- {number_rule} No symbols, no abbreviations the voice can't read.
- Energetic storyteller: suspense, surprise, "imagine this…", rhetorical questions, a light joke or playful sarcasm now and then. Never mean; nothing about religion, caste, gender, body-shaming or real private people.
- Talk WITH the viewer: "guess first…", "pause and comment your answer", "tag the friend who…". Do NOT greet, do NOT introduce the channel and do NOT ask to like/share/subscribe — the host's own recorded clips do that.

Visual aids (per item, never both on one item; nearly EVERY fact needs at least two):
""" + _VISUAL_RULES + """  For facts: picture on most story items (real scenes: animals, the body, space, places, inventions, people in history); anim when it shows a process, a comparison of sizes/numbers, a timeline or a journey. Never ask a picture for a map, a chart or text.

Structure (in this order):
1. type "title": title = the video title shown big, say = the HOOK in the first 15 seconds (2-3 sentences): tease the most shocking fact without revealing it, e.g. {hook_example}. items = [].
2. {n_facts} fact slides, counting DOWN from #{n_facts} to #1 (#1 = the most shocking). Each is type "points", title "#N · <headline in max 6 words>". Each fact is a mini-story of about {per_fact_words} spoken words (about {fact_seconds} seconds) — never under {min_fact_words}. Items in order (4-6 items):
   a. HOOK — a question, a "what if", or a strange situation that makes the viewer want the answer;
   b. SETUP — the background, the scene, the people or the animal involved;
   c. REVEAL — the surprising fact itself (show = the fact in max 10 words, with its number if any);
   d. WHY / HOW — the simple science or history behind it, with a vivid comparison ("that's like…");
   e. TWIST or BONUS — one more surprising detail most people don't know;
   f. SO WHAT — where it touches the viewer's life, or a funny reaction; often ends with a question to comment on.
   (Merge d-e-f into fewer items when a fact is simpler, but keep the length.)
   Between facts, a one-line bridge in the last item teases the next one ("But the next one is even crazier…").
3. type "summary": title "Quick recap" (in {language}), 3-4 items: the top 3 facts in a few words each, then "Which fact surprised you most? Comment its number!" (in {language}) as the last item.

Accuracy rules (very important — the channel's trust depends on it): only well-established, verifiable facts from science, the human body, space, animals, nature, history, geography, inventions and technology. No myths presented as facts (you MAY bust a popular myth clearly). Use "about"/"nearly" for approximate numbers with the commonly accepted value. No real crime cases, no claims about living private people, nothing political, religious-controversial, gory or unsafe to try at home.

Limits: max 6 items per slide. LENGTH: total spoken words (all say fields) must be AT LEAST {target_words}.
Write ORIGINAL storytelling — do not copy other videos.
Metadata: title = {title_rule} description = 2 lines about the video (same language style), then the numbered list of the fact headlines, then 3-5 hashtags. tags = 10-15 search phrases (mix English and Telugu-English where the video is Telugu). thumb_title = 2-3 BIG punchy words for the thumbnail, shown next to the host's shocked face (e.g. "BODY SHOCK", "SPACE SECRETS"{thumb_example}); thumb_tag = 2-4 words teaser that creates curiosity without giving the answer (e.g. "#1 Is Unbelievable"{tag_example})."""


def facts_word_budget(target_words: int, n_facts: int) -> dict:
    """Per-fact spoken-word guide for the facts prompt (hook + recap take ~8%)."""
    per = max(120, int(target_words * 0.92 / max(1, n_facts)))
    return {"per_fact_words": per, "min_fact_words": int(per * 0.8)}


def facts_system(language: str, n_facts: int, target_words: int, fact_seconds: int = 105) -> str:
    return FACTS_SYSTEM.format(
        n_facts=n_facts, target_words=target_words, anim_library=_anim_lib(), fact_seconds=int(fact_seconds),
        **facts_word_budget(target_words, n_facts),
        **FACTS_LANG["en" if (language or "").startswith("en") else "te"],
    )


QUIZ_RULE = (
    "QUIZ MOMENTS: on {n_quiz} of the facts (spread out — one early, one in the middle, one near the end; never #1), "
    "make the HOOK item a quiz. Set its quiz field to \"question | option A | option B | option C | right letter\" "
    "(e.g. \"How many hearts does an octopus have? | One | Three | Five | B\"): 3 short, believable options (max 4 "
    "words each), exactly one right. Its say = ask the question and read the three options aloud (\"…is it A, …, "
    "B, …, or C, …?\"), then \"Guess now — comment your answer!\" — the screen then runs a silent 3-2-1 countdown. "
    "Its show = the question in max 8 words. Do not give a picture to the quiz item (it would give the answer away). "
    "The NEXT item must open by revealing the answer clearly (\"The answer is B — three hearts!\"). Every other "
    "item: quiz = \"\"."
)


def facts_request(topic: str, n_facts: int, covered: list[str] | None = None, part: int | None = None,
                  research: str = "", full_screen: bool = False, quiz: bool = False) -> str:
    """The user message for a facts video: topic, series Part, facts to avoid, research."""
    parts = [f"Facts video topic: {topic}", f"Number of facts: {n_facts}"]
    if quiz:
        parts.append(QUIZ_RULE.format(n_quiz=2 if n_facts <= 6 else 3))
    if full_screen:
        parts.append("FULL-SCREEN PICTURE STYLE: each picture fills the whole screen behind the words (like a "
                     "documentary shot), so give a picture on 3-4 items of EVERY fact (each picture = a new shot: "
                     "a specific, striking, realistic scene — the animal, the place, the person in history, the "
                     "object close-up). Use anim only where a process or comparison really needs it. Keep every "
                     "show short (max ~8 words) — it is a caption over the picture.")
    if part:
        parts.append(f"This is Part {part} of the channel's series on this topic: end the YouTube title with "
                     f"\"| Part {part}\" and mention \"Part {part}\" nowhere else.")
    if covered:
        parts.append("Already covered in earlier videos of this channel — do NOT repeat any of these facts or close "
                     "variants of them (pick different facts):\n- " + "\n- ".join(covered))
    if research.strip():
        parts.append(
            "RECENT EVENTS MODE. Base every fact ONLY on these researched recent events (they are newer than your "
            "training). Say when each happened (e.g. \"last week\", \"on 12 December\"). Keep the numbers exactly as "
            "given. End the description with a \"Sources:\" list of the source links used.\n\n" + research.strip())
    parts.append("Write the complete facts video now.")
    return "\n\n".join(parts)


async def generate_facts(
    topic: str,
    n_facts: int = 7,
    target_words: int = 1500,
    language: str = "en-IN",
    fact_seconds: int = 105,
    covered: list[str] | None = None,
    part: int | None = None,
    research: str = "",
    full_screen: bool = False,
    quiz: bool = False,
) -> "LessonResult":
    """Call Claude to write a countdown facts video (lesson-shaped slides):
    English, or Telugu-English mix for te-IN."""
    client = _make_client()
    async with client.messages.stream(
        model=settings.CLAUDE_MODEL,
        max_tokens=64000,
        system=facts_system(language, n_facts, target_words, fact_seconds),
        messages=[{"role": "user", "content": facts_request(topic, n_facts, covered, part, research, full_screen, quiz)}],
        output_format=LessonResult,
    ) as stream:
        response = await stream.get_final_message()
    if response.stop_reason == "max_tokens":
        raise ValueError("Claude output was truncated (max_tokens). Try fewer facts or a shorter video.")
    result = _parsed(response, LessonResult)
    if not result.slides:
        raise ValueError("Claude returned no slides")
    return result


RECENT_SYSTEM = """You research RECENT real events for a family-friendly "amazing facts" YouTube video. Today is {today}.
Use web search to find {n} surprising, positive or awe-inspiring events from the last 30-45 days that match the topic: science discoveries, space missions, new technology, world records, nature and animal discoveries, health research, sports achievements, engineering marvels, inventions. {audience_pref}
Strictly avoid: crimes, accidents or disasters with victims, terrorism, war, elections and politics, religion, celebrity gossip, rumours, and anything about private people. Only events reported by reliable sources (major news outlets, space agencies, journals, official sites); confirm each with at least one source.
Output plain text, no preamble — for each event:
EVENT n: <one-line headline>
DATE: <date it happened or was announced>
FACTS: <3-5 sentences with the exact key numbers, names and why it is surprising>
SOURCE: <url>"""


RECENT_AUDIENCE = {
    "en": "Prefer events viewers in the USA and the UK care about (NASA and UK space news, US/UK science, big tech "
          "companies, US and British sports records, discoveries in America and Britain), plus big world news.",
    "te": "Prefer events Indian viewers care about, plus big world news.",
}


async def research_recent_facts(topic: str, n_facts: int, language: str = "te-IN") -> str:
    """Web-search recent events for a 'recent & trending' facts video.
    Returns a plain-text research brief (events with dates, facts, source links)."""
    from datetime import date

    client = _make_client()
    tools = [{"type": "web_search_20260318", "name": "web_search", "max_uses": min(12, n_facts + 4)}]
    messages: list = [{"role": "user", "content": f"Topic: {topic}\nFind {n_facts + 2} events."}]
    system = RECENT_SYSTEM.format(today=date.today().isoformat(), n=n_facts + 2,
                                  audience_pref=RECENT_AUDIENCE["en" if (language or "").startswith("en") else "te"])
    container = None
    response = None
    for _ in range(4):  # pause_turn: the server-side search loop hit its limit — continue it
        kwargs = {"container": container} if container else {}
        async with client.messages.stream(
            model=settings.CLAUDE_MODEL, max_tokens=16000, system=system, tools=tools, messages=messages, **kwargs,
        ) as stream:
            response = await stream.get_final_message()
        if getattr(response, "container", None) is not None:
            container = response.container.id
        if response.stop_reason != "pause_turn":
            break
        messages.append({"role": "assistant", "content": response.content})
    if response is None or response.stop_reason == "refusal":
        raise ValueError("Recent-events research was declined — try a different topic")
    text = "\n".join(b.text for b in response.content if getattr(b, "type", "") == "text").strip()
    if text.count("EVENT") < max(3, n_facts // 2):
        raise ValueError("Not enough recent events found for this topic — try a broader topic "
                         "(e.g. 'amazing science and space news this month')")
    return text


class ShortLineSpec(BaseModel):
    say: str   # what the narrator speaks (1-2 sentences)
    show: str  # on-screen key words (max ~8 words)
    pic: int   # 1-based index into that fact's pictures


class FactShortSpec(BaseModel):
    fact: int
    title: str
    description: str
    tags: list[str]
    lines: list[ShortLineSpec]


class FactShortsResult(BaseModel):
    shorts: list[FactShortSpec]


SHORTS_SYSTEM = """You turn the facts of a long YouTube facts video into YouTube SHORTS — one vertical Short per fact, {min_words}-{max_words} spoken words each (45-60 seconds). One narrator speaks to the viewer; each line shows a picture and its key words.

Language ({language}): {lang_rules}
{number_rule} No symbols or abbreviations the voice can't read.

Every Short must work ALONE, for a viewer who never saw the long video:
1. Line 1 = the HOOK, spoken in the first 2 seconds: a shocking claim or question that stops the scroll (no greeting, no channel name, no "in this video", no "fact number"). E.g. {hook_example}
2. Then the fact as a complete mini-story: setup → reveal → the simple why/how with a vivid comparison → one twist most people don't know. Short punchy sentences; every line must earn its place.
3. Last line: a quick payoff or a question to comment on, then point to the long video in {language}: the full video has {more} more facts like this, link in the description. No "like and subscribe".
- 4 to 7 lines; say = 1-2 sentences; show = the line's key words, max 8 words, in {language}.
- WORDS: total spoken words of each Short between {min_words} and {max_words} — count them.
- Use ONLY the facts, numbers and claims in the given story (no new claims). Re-word it freshly for Shorts — do not copy the long video's sentences.
- pic = the number of the fact's picture that fits the line best (1..k). Change the picture every 1-2 lines and use each picture at least once when the fact has several.
- title: curiosity-driven, under 60 characters, no false clickbait, ends with " #Shorts". {title_style}
- description: 1-2 lines (same language style) + 3-5 hashtags including #Shorts{tag_extra}. No links (the app adds the full-video link).
- tags: 6-10 search phrases.
Return one Short for every fact given, with its fact number."""


def shorts_system(language: str, n_facts: int, pace: float = 1.0) -> str:
    from app.services.fact_shorts import word_range

    lo, hi = word_range(language, pace)
    lk = "en" if (language or "").startswith("en") else "te"
    L = FACTS_LANG[lk]
    return SHORTS_SYSTEM.format(
        min_words=lo, max_words=hi, language=L["language"], lang_rules=L["lang_rules"],
        number_rule=L["number_rule"], hook_example=L["hook_example"], more=max(1, n_facts - 1),
        title_style=("English." if lk == "en" else
                     'Telugu-English mix like "మన Body లో ఈ Bone కి connection లేదు 😱 #Shorts".'),
        tag_extra="" if lk == "en" else " and #TeluguFacts",
    )


def shorts_request(digest: list[dict], video_title: str) -> str:
    parts = [f"Long video: {video_title}", "Facts to turn into Shorts:"]
    for f in digest:
        pics = "\n".join(f"   picture {i + 1}: {p}" for i, p in enumerate(f["pictures"]))
        parts.append(f"FACT {f['fact']} — {f['headline']}\n Story: {f['story']}\n Pictures:\n{pics}")
    parts.append("Write the Shorts now.")
    return "\n\n".join(parts)


async def write_fact_shorts(digest: list[dict], language: str, video_title: str, n_facts: int,
                            pace: float = 1.0) -> FactShortsResult:
    """Claude rewrites each fact of a facts video as a 45-60 s YouTube Short."""
    client = _make_client()
    async with client.messages.stream(
        model=settings.CLAUDE_MODEL,
        max_tokens=32000,
        system=shorts_system(language, n_facts, pace),
        messages=[{"role": "user", "content": shorts_request(digest, video_title)}],
        output_format=FactShortsResult,
    ) as stream:
        response = await stream.get_final_message()
    if response.stop_reason == "max_tokens":
        raise ValueError("Claude output was truncated — try fewer Shorts at once")
    result = _parsed(response, FactShortsResult)
    if not result.shorts:
        raise ValueError("Claude returned no Shorts")
    return result


# ------------------------------------------------------------------ web series

class StoryCharacterSpec(BaseModel):
    id: str            # short lowercase id, e.g. "ravi"
    name: str          # display name in the story's language/script
    role: str          # hero | heroine | villain | comic | friend | parent | elder | kid | support
    gender: str        # male | female
    age: int
    look: str          # English description for the portrait painter: face, hair, clothes, era
    personality: str
    speech_style: str  # how they talk: slang, catchphrase, rhythm


class EpisodePlanSpec(BaseModel):
    episode: int
    title: str
    plot: str          # 3-5 sentences
    cliffhanger: str


class SeriesBibleSpec(BaseModel):
    title: str
    tagline: str
    logline: str
    setting: str
    tone: str
    poster_prompt: str  # English art prompt for the key art (no text)
    characters: list[StoryCharacterSpec]
    season_arc: str
    episodes: list[EpisodePlanSpec]


class WeekPlanSpec(BaseModel):
    episodes: list[EpisodePlanSpec]


class StoryLineSpec(BaseModel):
    char: str     # character id, or "narrator"
    emotion: str  # one of the allowed emotions
    say: str      # the spoken line


class StorySceneSpec(BaseModel):
    place: str         # short location name (reuse known names exactly)
    place_prompt: str  # English art prompt for the background (no people, no text)
    blocking: str      # English: where each character is and what they physically do in this scene
    lines: list[StoryLineSpec]


class EpisodeScriptSpec(BaseModel):
    title: str          # episode title
    youtube_title: str
    description: str
    tags: list[str]
    thumb_text: str     # 2-4 punchy words for the thumbnail
    cold_open: str      # narrator: "previously on…" recap (or the story's opening for episode 1)
    scenes: list[StorySceneSpec]
    summary: str        # what happened, for the next episodes' continuity


STORY_LANG = {
    "te": {
        "language": "Telugu",
        "nativity": (
            "Telugu nativity: Telugu names, families and relationships (amma, nanna, bava, maradalu, babai…), real "
            "Telugu places (Hyderabad colonies, Vizag beach, Godavari villages, Vijayawada, Tirupati, Warangal…), "
            "festivals, food, college and office life, village politics, Telugu cinema-style punch dialogues, mass "
            "hero moments and a comedy track — but original characters, never real people."
        ),
        "speech": (
            "Dialogue in natural spoken Telugu written in Telugu script, the way people really talk in Telugu web "
            "series — with the English words Telugu people actually use (sorry, please, phone, office, boss, love, "
            "tension, super…) in English letters. Each character keeps their own dialect and slang (Hyderabadi, "
            "Godavari, Rayalaseema…). Numbers as spoken words."
        ),
    },
    "en": {
        "language": "English",
        "nativity": (
            "US/UK nativity: American or British characters, names, towns and cities, schools, offices, "
            "neighbourhoods, holidays, food and pop culture, in the style of popular US/UK web series — original "
            "characters, never real people."
        ),
        "speech": ("Natural spoken American or British English (pick per character), contractions, slang that fits "
                   "each character's age and background. Numbers as spoken words."),
    },
}

SERIES_SYSTEM = """You are the head writer of a {language} web series for YouTube (genres: {genres}). Each episode is about {minutes} minutes; six episodes come out Monday to Saturday and on Sunday they are joined into one movie — so every WEEK (6 episodes) must work as a complete movie-like story arc with a satisfying end, while the season keeps bigger threads and characters going.

{nativity}

Create the series bible:
- title (catchy, in {language}{title_note}), tagline, logline (2-3 sentences), setting (place and time), tone.
- 4 to 7 characters: always a clear hero/heroine (or lead), a villain or antagonist (or a strong source of conflict for comedy/love), a comic or friend character, plus supporting family/elders as the genre needs. id = short lowercase latin id; name in the story's script; look = an English description a portrait painter can draw the same way every time (face shape, hair, skin tone, age, clothes, one signature detail); speech_style = how they talk.
- season_arc: the long story (4-6 sentences).
- episodes: the plan for week 1 — 6 episodes, each with title, plot (3-5 sentences) and a strong cliffhanger; episode 6 ends the week's arc but opens a new question for next week.
- poster_prompt: English art prompt for the series key art (mood, place, colours; no text).
Keep it YouTube-safe: romance is warm and tasteful (no explicit content), horror is atmospheric and suspenseful (no gore), villains can be rude and threatening but no slurs, no caste/religion attacks, nothing about real people."""

EPISODE_SYSTEM = """You write one episode of a {language} web series for YouTube, as a voiced audio drama: each line is spoken by one character's own AI voice while their portrait shows on screen over a background of the place.

{nativity}

{speech}

Write it like a binge-worthy TV serial:
- cold_open: the narrator's opening (2-4 sentences): for episode 1 set the scene and hook the viewer; later episodes give a fast, gripping "previously" recap.
- scenes: {scenes_lo} to {scenes_hi} scenes.{short_note} place = a short location name (reuse the KNOWN PLACES names exactly when the scene happens there, so the same background returns); place_prompt = English art prompt for that background (no people, no text).
- blocking = one or two English sentences of stage directions for the camera: where each character is and what they physically do, like real people (e.g. "Ravi sits at his office desk typing, coffee mug beside him; Sita stands next to him holding files"). Use real everyday places and actions: office chairs, canteen tables, meeting rooms, sofas at home, auto-rickshaws, college benches.
- lines: dialogue-driven. char = the character id, or "narrator" only for short scene-setting/action lines (sparingly). Each line = 1-2 sentences, max ~25 words, in that character's own voice and slang.
- ACTING: the lines are performed by an expressive AI actor voice. Inside say you may add short English audio tags in square brackets right where a sound or delivery happens — [laughs], [chuckles], [sighs], [gasps], [whispers], [crying], [shouting], [nervous laugh], [clears throat], [pause] — at most 2 per line, never in narrator lines. Tags are performed, not shown.
- emotion = one of: {emotions}. Write the emotion INTO the words so the voice can act it (exclamations, "Haha!", "Ayyo!", "Oh my God", stammering "I… I didn't…", pauses with "…"). Mix emotions within a scene; give the villain menace, the comic real jokes, the lovers chemistry.
- Follow the episode plan, keep continuity with earlier episodes, and end on the plan's cliffhanger (do not add a "next episode" line — the app adds it).
- LENGTH: the spoken words of all lines together must be AT LEAST {words} (about {minutes} minutes). Count.
- title = the episode title; youtube_title = "<series title> | Episode N | <hook>" style, under 90 characters; description = 2-3 lines teasing the episode (no spoilers of the cliffhanger) + 5 hashtags; tags = 10-15 search phrases; thumb_text = 2-4 punchy words; summary = 4-6 sentences of what happened (for continuity).
Keep it YouTube-safe (tasteful romance, no gore, no slurs, nothing about real people)."""


def series_system(language: str, genres: list[str], minutes: int) -> str:
    lk = "en" if (language or "").startswith("en") else "te"
    L = STORY_LANG[lk]
    return SERIES_SYSTEM.format(language=L["language"], genres=", ".join(genres) or "drama", minutes=minutes,
                                nativity=L["nativity"],
                                title_note="" if lk == "en" else " — Telugu script, may mix one English word")


def episode_system(language: str, minutes: int, words: int) -> str:
    from app.services.series import EMOTIONS, scene_range

    lo, hi = scene_range(minutes)
    short = (" SHORT FORMAT: cold_open is ONE sentence, start inside the conflict, one twist, a punchy ending —"
             " every line must count." if minutes <= 5 else "")

    lk = "en" if (language or "").startswith("en") else "te"
    L = STORY_LANG[lk]
    return EPISODE_SYSTEM.format(language=L["language"], nativity=L["nativity"], speech=L["speech"],
                                 emotions=", ".join(EMOTIONS), words=words, minutes=minutes,
                                 scenes_lo=lo, scenes_hi=hi, short_note=short)


def bible_digest(bible: dict) -> str:
    chars = "\n".join(
        f"- {c['id']}: {c['name']} ({c['role']}, {c['gender']}, {c['age']}) — {c.get('personality', '')} "
        f"Talks: {c.get('speech_style', '')}" for c in bible.get("characters") or [])
    return (f"SERIES: {bible.get('title')} — {bible.get('logline')}\nSetting: {bible.get('setting')}\n"
            f"Tone: {bible.get('tone')}\nSeason arc: {bible.get('season_arc')}\nCHARACTERS (use these ids):\n{chars}")


async def generate_series_bible(language: str, genres: list[str], idea: str, minutes: int) -> SeriesBibleSpec:
    client = _make_client()
    async with client.messages.stream(
        model=settings.CLAUDE_MODEL,
        max_tokens=16000,
        system=series_system(language, genres, minutes),
        messages=[{"role": "user", "content": (
            f"Story idea from the creator: {idea.strip()}" if idea.strip()
            else "Invent a fresh, original story idea that will hook viewers from episode 1.")
            + "\n\nWrite the series bible now."}],
        output_format=SeriesBibleSpec,
    ) as stream:
        response = await stream.get_final_message()
    result = _parsed(response, SeriesBibleSpec)
    if not result.characters:
        raise ValueError("Claude returned no characters")
    return result


async def plan_next_week(bible: dict, language: str, minutes: int, first_episode: int) -> WeekPlanSpec:
    client = _make_client()
    done = "\n".join(f"Episode {k}: {v}" for k, v in sorted((bible.get("summaries") or {}).items(),
                                                             key=lambda kv: int(kv[0])))
    genres = bible.get("genres") or []
    async with client.messages.stream(
        model=settings.CLAUDE_MODEL,
        max_tokens=8000,
        system=series_system(language, genres, minutes),
        messages=[{"role": "user", "content": (
            f"{bible_digest(bible)}\n\nWHAT HAPPENED SO FAR:\n{done or '(nothing yet)'}\n\n"
            f"Plan the NEXT week: episodes {first_episode} to {first_episode + 5} (6 episodes), a complete weekly "
            f"arc that continues the season. Return only the episodes.")}],
        output_format=WeekPlanSpec,
    ) as stream:
        response = await stream.get_final_message()
    result = _parsed(response, WeekPlanSpec)
    if not result.episodes:
        raise ValueError("Claude returned no episode plans")
    return result


async def write_episode(bible: dict, language: str, minutes: int, words: int, episode: int) -> EpisodeScriptSpec:
    from app.services.series import episode_plan

    plan = episode_plan(bible, episode) or {}
    week = next((w for w in bible.get("weeks") or [] if any(p.get("episode") == episode for p in w)), [])
    done = "\n".join(f"Episode {k}: {v}" for k, v in sorted((bible.get("summaries") or {}).items(),
                                                             key=lambda kv: int(kv[0])) if int(k) < episode)
    places = ", ".join((bible.get("places") or {}).keys()) or "(none yet)"
    week_txt = "\n".join(f"Ep {p['episode']}: {p['title']} — {p['plot']}" for p in week)
    client = _make_client()
    async with client.messages.stream(
        model=settings.CLAUDE_MODEL,
        max_tokens=64000,
        system=episode_system(language, minutes, words),
        messages=[{"role": "user", "content": (
            f"{bible_digest(bible)}\n\nTHIS WEEK'S PLAN:\n{week_txt}\n\nSTORY SO FAR:\n{done or '(this is the first episode)'}"
            f"\n\nKNOWN PLACES: {places}\n\nWRITE EPISODE {episode}: {plan.get('title', '')}\nPlot: {plan.get('plot', '')}"
            f"\nEnd on this cliffhanger: {plan.get('cliffhanger', '')}")}],
        output_format=EpisodeScriptSpec,
    ) as stream:
        response = await stream.get_final_message()
    if response.stop_reason == "max_tokens":
        raise ValueError("Claude output was truncated — try a shorter episode length")
    result = _parsed(response, EpisodeScriptSpec)
    if not result.scenes:
        raise ValueError("Claude returned no scenes")
    return result


class FactIdea(BaseModel):
    label: str  # 1-3 word chip label
    topic: str  # the full topic line to give the facts writer
    why: str  # one short line: why viewers will click


class FactIdeas(BaseModel):
    ideas: list[FactIdea]


async def suggest_fact_topics(language: str, done_topics: list[str], n: int = 8) -> list[FactIdea]:
    """Fresh facts-video topic ideas the channel hasn't made yet."""
    client = _make_client()
    english = (language or "").startswith("en")
    lang = "English-speaking viewers in the USA and the UK" if english else "Telugu-English (Telugu viewers)"
    done = "\n- ".join(done_topics[:80]) or "(none yet)"
    if english:
        about = ("a family-friendly YouTube 'amazing facts' channel for viewers in the USA and the UK (countdown of "
                 "facts, each told as a short story). Suggest topics US and UK viewers search for and watch most: "
                 "American and British history, US presidents, the royal family, NASA and space, the human body, "
                 "psychology, animals, oceans, the Titanic, World War II, famous brands and fast food, money, "
                 "strange laws, inventions, sports records, films and pop culture")
    else:
        about = ("a family-friendly Indian YouTube 'amazing facts' channel (countdown of facts, each told as a short "
                 "story). Suggest topics with high curiosity and search demand: the human body, space, animals, "
                 "oceans, history, inventions, countries, food science, technology, India")
    response = await client.messages.parse(
        model=settings.CLAUDE_MODEL,
        max_tokens=4000,
        system=(f"You plan topics for {about}. No crime, politics, religion-controversy or gore. Labels are 1-3 "
                "words in English; topics are one clear line in English."),
        messages=[{"role": "user", "content": (
            f"Viewers: {lang}. Suggest {n} NEW topics, different from what the channel already made:\n- {done}")}],
        output_format=FactIdeas,
    )
    return list(_parsed(response, FactIdeas).ideas)[:n]


class StoryIdea(BaseModel):
    title: str  # catchy series title a young viewer would click
    idea: str  # 1-2 line premise with the hook / twist, given to the series writer
    why: str  # one short line: why it can go viral


class StoryIdeas(BaseModel):
    ideas: list[StoryIdea]


async def suggest_story_ideas(language: str, genres: list[str], minutes: int, avoid: list[str],
                              n: int = 6) -> list[StoryIdea]:
    """Fresh, viral-leaning web-series premises for the picked genres (different on every call)."""
    import random

    client = _make_client()
    english = (language or "").startswith("en")
    if english:
        who = ("viewers aged 16-30 in the USA and the UK. American/British characters, cities and culture. Think of "
               "what young people binge on YouTube, Netflix, TikTok and vertical micro-drama apps right now: secret "
               "identities, fake dating, enemies-to-lovers, revenge glow-ups, workplace rivalry, roommates, "
               "influencer life, dating apps, AI and tech twists, true-crime-style mysteries, cosy horror")
        lang_rule = "Write titles and premises in English."
    else:
        who = ("Telugu viewers aged 16-30 in Andhra Pradesh, Telangana and abroad. Telugu nativity: Hyderabad IT and "
               "startups, hostels and PGs, engineering colleges, Ameerpet coaching, Godavari villages, Vizag beach, "
               "NRI families, metro rides, Irani chai. Think of what young Telugu viewers binge right now: Telugu web "
               "series and short dramas, mass punch dialogues, bava-maradalu and campus love, roommate comedy, "
               "office politics, startup dreams, dating-app twists, Instagram-reel fame, family pressure about "
               "marriage and job, revenge comebacks, village horror comedy")
        lang_rule = ("Write titles in Telugu script or catchy Tenglish (Telugu words in English letters, like young "
                     "people type); premises in simple Tenglish so the creator reads them quickly.")
    angle = random.choice(["a shocking first-episode twist", "a strong hero/heroine everyone will root for",
                           "a relatable everyday problem turned dramatic", "a funny situation that keeps escalating",
                           "a secret that one character is hiding", "an unexpected pair forced to work together"])
    seen = "\n- ".join(a[:120] for a in avoid[:40]) or "(none)"
    length = "very short 2-5 minute episodes (micro-drama: every episode ends on a cliffhanger)" if minutes <= 5 \
        else f"{minutes}-minute episodes, Mon-Sat, with a Sunday movie"
    response = await client.messages.parse(
        model=settings.CLAUDE_MODEL,
        max_tokens=3000,
        system=(f"You are a hit web-series creator for YouTube. Audience: {who}. Suggest original premises (never "
                "copy an existing show, film or its characters) that can go viral: a strong hook in the first 10 "
                "seconds, clear emotions (love, anger, fear, comedy), cliffhangers and a title young people click. "
                "Family-friendly: no explicit content, no gore, no politics or religion controversy. " + lang_rule),
        messages=[{"role": "user", "content": (
            f"Genres: {', '.join(genres) or 'any'}. Format: {length}. Lean towards {angle}. Give {n} different "
            f"premises, each clearly different from the others and from these already-seen ideas:\n- {seen}")}],
        output_format=StoryIdeas,
    )
    return list(_parsed(response, StoryIdeas).ideas)[:n]


_LESSON_LANG = {
    "te": {
        "say_example": "ఎక్స్ స్క్వేర్ మైనస్ ఐదు ఎక్స్ ప్లస్ ఆరు సమానం సున్నా",
        "cont_label": "కొనసాగింపు",
        "english_note": "",
    },
    "en": {
        "say_example": '"x squared minus five x plus six equals zero"',
        "cont_label": "continued",
        "english_note": (
            "\nEnglish: simple, clear Indian-classroom English for students whose first language may not be"
            " English — short sentences, common words, explain any technical term the first time it is used."
        ),
    },
}


def _anim_lib() -> str:
    from app.services.lesson_anim import library_prompt

    return library_prompt()


def lesson_examples(target_words: int) -> str:
    """How many worked examples fit the target length."""
    if target_words <= 700:
        return "2 to 3"
    if target_words <= 1300:
        return "3 to 4"
    if target_words <= 2000:
        return "5 to 6"
    return "7 to 9"


class LessonExtension(BaseModel):
    slides: list[LessonSlideSpec]


async def extend_lesson(
    lesson: dict,
    extra_words: int,
    language: str = "en-IN",
    class_name: str = "Class 10",
    subject: str = "Mathematics",
    syllabus: str = "",
) -> list[dict]:
    """The lesson came out too short: Claude writes EXTRA slides (more worked
    examples / explanation) to insert after the last worked example."""
    language_name = LANGUAGE_NAMES.get(language, language)
    client = _make_client()
    async with client.messages.stream(
        model=settings.CLAUDE_MODEL,
        max_tokens=48000,
        system=LESSON_SYSTEM.format(
            language=language_name, target_words=extra_words,
            class_name=class_name or "Class 10", subject=subject or "Mathematics",
            syllabus=_syllabus_label(syllabus, class_name), examples=lesson_examples(extra_words), anim_library=_anim_lib(),
            **_LESSON_LANG["en" if language.startswith("en") else "te"],
        ),
        messages=[{
            "role": "user",
            "content": (
                _lesson_digest(lesson)
                + "\n\nThis lesson already exists but is TOO SHORT for the video length. Do NOT rewrite it and do not"
                f" repeat its examples. Write ONLY NEW slides with AT LEAST {extra_words} spoken words in total, to be"
                " inserted right after its last worked example: more worked examples as 'steps' slides (rising to"
                " board-exam level, each ending with a check), and 'points' slides that deepen the concept where"
                " useful. No title, summary, practice or common-mistakes slides — those already exist."
            ),
        }],
        output_format=LessonExtension,
    ) as stream:
        response = await stream.get_final_message()
    if response.stop_reason == "max_tokens":
        raise ValueError("Claude output was truncated (max_tokens)")
    result = _parsed(response, LessonExtension)
    return [s.model_dump() for s in result.slides if s.type not in ("title", "summary", "cta")]


def _syllabus_label(key: str, class_name: str = "") -> str:
    from app.services.lesson_slides import syllabus_label

    if (key or "ap_ts") == "ap_ts" and ("inter" in (class_name or "").lower() or "ఇంటర్" in (class_name or "")):
        # Intermediate: AP uses the NCERT books (BIEAP), TS the Telugu Academy books (TSBIE).
        return ("Andhra Pradesh / Telangana Intermediate (AP BIEAP — NCERT books; "
                "TS TSBIE — Telugu Academy books; EAMCET/EAPCET-relevant)")
    return syllabus_label(key or None)


async def generate_lesson(
    topic: str,
    language: str = "te-IN",
    target_words: int = 1300,
    class_name: str = "10వ తరగతి",
    subject: str = "గణితం",
    style_prompt: str = "",
    syllabus: str = "",
) -> LessonResult:
    """Call Claude to write a structured board lesson for `topic`."""
    language_name = LANGUAGE_NAMES.get(language, language)
    client = _make_client()
    async with client.messages.stream(
        model=settings.CLAUDE_MODEL,
        max_tokens=64000,
        system=LESSON_SYSTEM.format(
            language=language_name, target_words=target_words,
            class_name=class_name or "10th class", subject=subject or "Mathematics",
            syllabus=_syllabus_label(syllabus, class_name), examples=lesson_examples(target_words), anim_library=_anim_lib(),
            **_LESSON_LANG["en" if language.startswith("en") else "te"],
        ),
        messages=[
            {
                "role": "user",
                "content": (
                    f"Lesson topic / chapter: {topic}\n"
                    f"Class: {class_name}\nSubject: {subject}\nSyllabus: {_syllabus_label(syllabus, class_name)}\n"
                    f"Channel style guidance:\n{style_prompt or '(none)'}\n\n"
                    "Write the complete lesson now."
                ),
            }
        ],
        output_format=LessonResult,
    ) as stream:
        response = await stream.get_final_message()

    if response.stop_reason == "max_tokens":
        raise ValueError("Claude output was truncated (max_tokens). Try a shorter target duration.")
    result = None
    for obj in (response, *getattr(response, "content", [])):
        val = getattr(obj, "parsed_output", None)
        if val is None:
            val = getattr(obj, "parsed", None)
        if val is not None:
            result = val
            break
    if result is None:
        import json

        text = "".join(getattr(b, "text", "") or "" for b in getattr(response, "content", []))
        if not text.strip():
            raise ValueError(f"Claude returned no lesson (stop_reason={response.stop_reason})")
        result = json.loads(text)
    if not isinstance(result, LessonResult):
        result = LessonResult.model_validate(result)
    if not result.slides:
        raise ValueError("Claude returned no slides")
    return result


class LessonFixSlide(BaseModel):
    index: int  # index of the slide being replaced (as given in the request)
    slide: LessonSlideSpec


class LessonFixResult(BaseModel):
    slides: list[LessonFixSlide]


LESSON_FIX_SYSTEM = """You are a careful maths teacher correcting board slides of a {class_name} {subject} video lesson in {language}. An automatic SymPy checker found mistakes in some math steps.

For each slide given, return the corrected slide with the same index:
- Fix every wrong calculation or step, and any later steps that depend on it, so the whole worked example is correct.
- Update BOTH show (the board LaTeX, matplotlib mathtext, no $ signs) AND say (the spoken words, numbers written as words in {language}) so the voice matches the board.
- Keep everything that is correct unchanged: same slide type and title, same teaching style, same item count where possible (max 7 items).
- Same rules as the original lesson: one step per item; no \\text, no environments."""


async def fix_lesson_math(
    slides: list[dict],
    language: str = "te-IN",
    class_name: str = "10వ తరగతి",
    subject: str = "గణితం",
) -> LessonFixResult:
    """Ask Claude to repair slides the SymPy checker flagged.
    `slides` = [{"index": i, "slide": {...}, "problems": ["item 3: …", …]}]."""
    import json

    language_name = LANGUAGE_NAMES.get(language, language)
    client = _make_client()
    async with client.messages.stream(
        model=settings.CLAUDE_MODEL,
        max_tokens=16000,
        system=LESSON_FIX_SYSTEM.format(language=language_name, class_name=class_name, subject=subject),
        messages=[{
            "role": "user",
            "content": "Slides with problems (JSON):\n" + json.dumps(slides, ensure_ascii=False, indent=1)
                       + "\n\nReturn the corrected slides.",
        }],
        output_format=LessonFixResult,
    ) as stream:
        response = await stream.get_final_message()
    result = None
    for obj in (response, *getattr(response, "content", [])):
        val = getattr(obj, "parsed_output", None)
        if val is None:
            val = getattr(obj, "parsed", None)
        if val is not None:
            result = val
            break
    if result is None:
        text = "".join(getattr(b, "text", "") or "" for b in getattr(response, "content", []))
        if not text.strip():
            raise ValueError(f"Claude returned no fix (stop_reason={response.stop_reason})")
        result = json.loads(text)
    if not isinstance(result, LessonFixResult):
        result = LessonFixResult.model_validate(result)
    return result


# ---------------------------------------------------------------- question banks (paid)

class QBankMCQ(BaseModel):
    q: str
    options: list[str]  # exactly 4
    answer: int  # index 0-3 of the correct option
    explain: str  # one-line reason (shown in the answer key)


class QBankShort(BaseModel):
    q: str
    answer: str  # model answer, 1-4 sentences / short working


class QBankStep(BaseModel):
    kind: str  # "math" (mathtext LaTeX, no $) | "text"
    show: str


class QBankLong(BaseModel):
    q: str
    steps: list[QBankStep]  # full worked solution, one step per item
    answer: str  # final answer in one line


class QuestionBankResult(BaseModel):
    mcq: list[QBankMCQ]
    short: list[QBankShort]
    long: list[QBankLong]


QBANK_SYSTEM = """You are an experienced {class_name} {subject} teacher and board-exam paper setter ({syllabus} syllabus). Write a PAID practice question bank for one lesson, in {language}. Students buy it to prepare for exams, so it must be accurate, exam-relevant and clearly better than free material.

Write:
- mcq: {n_mcq} multiple-choice questions (1 mark), exactly 4 options each, one correct (answer = its index 0-3), explain = one short line why. Include common-mistake distractors.
- short: {n_short} short-answer questions (2 marks) with model answers (brief working where needed).
- long: {n_long} long-answer questions (4-5 marks, board-exam level) with a complete worked solution: steps (one step per item, like a teacher writing on the board) and the final answer.

Rules:
- Cover the WHOLE lesson; order each section from easy to exam-level; include 2-3 higher-order (application / reasoning) questions.
- Original questions — do not copy textbook exercises or past papers verbatim (you may follow their style).
- In q, options, explain, answer and short answers write maths with Unicode (x², √, π, ½, ≤, ×) — NO LaTeX there.
- In long-answer steps: kind "math" for an equation/expression, written as matplotlib mathtext LaTeX WITHOUT $ signs (^ _ \\frac{{}}{{}} \\sqrt{{}} \\pm \\times \\div \\cdot \\pi \\theta \\sin \\cos \\tan \\Rightarrow \\quad \\mathrm{{}}; no \\text, no environments); kind "text" for a short explanation line.
- Every answer must be correct: solve each problem yourself and verify by substitution before writing it.
- Simple, clear exam English for students whose first language may not be English."""


def _lesson_digest(lesson: dict) -> str:
    """Compact text of a lesson (board lines + what the teacher said)."""
    lines = [f"Lesson: {lesson.get('title', '')}"]
    for s in lesson.get("slides") or []:
        if s.get("type") == "cta":
            continue
        lines.append(f"\n## {s.get('title', '')} ({s.get('type')})")
        if s.get("say"):
            lines.append(f"  (teacher) {s['say']}")
        for it in s.get("items") or []:
            if it.get("speaker") == "student":
                lines.append(f"  (student) {it.get('say') or it.get('show', '')}")
                continue
            lines.append(f"  - {it.get('show', '')}" + (f"   [{it['note']}]" if it.get("note") else ""))
    return "\n".join(lines)


def _parsed(response, model):
    import json

    result = None
    for obj in (response, *getattr(response, "content", [])):
        val = getattr(obj, "parsed_output", None)
        if val is None:
            val = getattr(obj, "parsed", None)
        if val is not None:
            result = val
            break
    if result is None:
        text = "".join(getattr(b, "text", "") or "" for b in getattr(response, "content", []))
        if not text.strip():
            raise ValueError(f"Claude returned nothing (stop_reason={response.stop_reason})")
        result = json.loads(text)
    return result if isinstance(result, model) else model.model_validate(result)


async def generate_question_bank(
    lesson: dict,
    language: str = "en-IN",
    class_name: str = "Class 10",
    subject: str = "Mathematics",
    n_mcq: int = 15,
    n_short: int = 8,
    n_long: int = 5,
    syllabus: str = "",
) -> QuestionBankResult:
    """Claude writes a question bank (MCQ / short / long with worked solutions) for a lesson."""
    language_name = LANGUAGE_NAMES.get(language, language)
    client = _make_client()
    async with client.messages.stream(
        model=settings.CLAUDE_MODEL,
        max_tokens=48000,
        system=QBANK_SYSTEM.format(language=language_name, class_name=class_name, subject=subject,
                                   syllabus=_syllabus_label(syllabus, class_name), n_mcq=n_mcq, n_short=n_short, n_long=n_long),
        messages=[{"role": "user", "content": _lesson_digest(lesson) + "\n\nWrite the question bank now."}],
        output_format=QuestionBankResult,
    ) as stream:
        response = await stream.get_final_message()
    if response.stop_reason == "max_tokens":
        raise ValueError("Claude output was truncated (max_tokens)")
    result = _parsed(response, QuestionBankResult)
    if not (result.mcq or result.short or result.long):
        raise ValueError("Claude returned an empty question bank")
    return result


class QBankLongFix(BaseModel):
    index: int
    item: QBankLong


class QBankLongFixResult(BaseModel):
    items: list[QBankLongFix]


async def fix_question_bank_long(items: list[dict], language: str = "en-IN") -> QBankLongFixResult:
    """Repair long-answer solutions the SymPy checker flagged.
    `items` = [{"index": i, "item": {...}, "problems": [...]}]."""
    import json

    client = _make_client()
    async with client.messages.stream(
        model=settings.CLAUDE_MODEL,
        max_tokens=16000,
        system=(
            "You are a careful maths teacher correcting worked solutions in a paid question bank "
            f"({LANGUAGE_NAMES.get(language, language)}). A SymPy checker found wrong steps. For each item return the "
            "corrected item with the same index: fix the wrong step and every later step and the final answer that "
            "depend on it. If the QUESTION itself is flawed, fix the question too. Same formats: steps kind 'math' = "
            "mathtext LaTeX without $, kind 'text' = short line; q and answer use Unicode maths, no LaTeX."
        ),
        messages=[{"role": "user", "content": "Items with problems (JSON):\n"
                   + json.dumps(items, ensure_ascii=False, indent=1) + "\n\nReturn the corrected items."}],
        output_format=QBankLongFixResult,
    ) as stream:
        response = await stream.get_final_message()
    return _parsed(response, QBankLongFixResult)
