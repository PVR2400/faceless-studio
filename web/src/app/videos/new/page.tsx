"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Input } from "../../../components/ui";
import { CBSE_CLASSES, CBSE_SUBJECTS } from "../../../lib/cbse";
import { chapterValue, lessonChapters, subjectKey } from "../../../lib/apts";
import { interSubjects, interYear } from "../../../lib/inter";
import FactsFields, { DEFAULT_FACT_SECONDS, factsVoiceMinutes as voiceMins } from "./FactsFields";
import { fetchHostClips, type HostClip } from "../../channels/HostClips";
import {
  DEFAULT_TEACHER_VOICE,
  LESSON_PACES,
  lessonWords,
  paceLabel,
  parseVoiceKey,
  teacherVoiceGroups,
  voiceFitsTeacher,
  voiceKey,
  type TeacherKind,
} from "../../../lib/voices";

const API = "/backend"; // same-origin proxy: checks login, adds the API key

type Channel = {
  id: number;
  name: string;
  language: string;
  visual_style_prompt?: string | null;
  style_image_desc?: string | null;
  voice_id?: string | null;
  tts_model?: string | null;
  tts_pace?: number | null;
};

// Lesson class/subject choices per lesson language (index 4 = Class 10 default).
const LESSON_OPTS = {
  "en-IN": {
    classes: ["Class 6", "Class 7", "Class 8", "Class 9", "Class 10", "Inter 1st Year", "Inter 2nd Year"],
    subjects: ["Mathematics", "Physical Science", "Chemistry", "Biology", "Social Studies", "English", "Telugu", "Hindi"],
  },
  "te-IN": {
    classes: ["6వ తరగతి", "7వ తరగతి", "8వ తరగతి", "9వ తరగతి", "10వ తరగతి", "ఇంటర్ 1వ సంవత్సరం", "ఇంటర్ 2వ సంవత్సరం"],
    subjects: ["గణితం", "భౌతిక శాస్త్రం", "రసాయన శాస్త్రం", "జీవ శాస్త్రం", "సాంఘిక శాస్త్రం", "English", "తెలుగు", "హిందీ"],
  },
} as const;

type Syllabus = "cbse" | "ap_ts";

// Class / subject lists for the chosen language + syllabus.
function lessonOpts(
  lang: "en-IN" | "te-IN",
  syllabus: Syllabus,
  className?: string,
): { classes: readonly string[]; subjects: readonly string[] } {
  const base =
    lang === "te-IN"
      ? LESSON_OPTS["te-IN"]
      : syllabus === "cbse"
      ? { classes: CBSE_CLASSES, subjects: CBSE_SUBJECTS }
      : LESSON_OPTS["en-IN"];
  // Intermediate has its own subjects (Maths 1A/1B…, Physics, Botany…).
  const year = interYear(className || ""); // (CBSE has no Inter classes here)
  return year ? { classes: base.classes, subjects: interSubjects(year, lang) } : base;
}
// Clickable "focus" ideas under the focus box (per subject). Several can be
// picked; 🔥 ideas are the formats students search for most.
type FocusHint = { label: string; text: string; hot?: boolean };
function focusHints(subject: string, minutes: number): FocusHint[] {
  const key = subjectKey(subject);
  const group =
    key === "Mathematics"
      ? "maths"
      : ["Science", "Physical Science", "Biology"].includes(key)
      ? "science"
      : ["Social Science", "Social Studies"].includes(key)
      ? "social"
      : ["Telugu", "Hindi"].includes(key)
      ? "language"
      : key === "English"
      ? "english"
      : "other";
  const common: FocusHint[] = [
    { label: "Core idea", text: "The core idea explained simply, with 2 easy worked examples" },
    {
      label: "Exam examples",
      text: "2 board-exam style questions solved step by step, plus common mistakes students make",
    },
  ];
  const bySubject: Record<string, FocusHint[]> = {
    maths: [
      { label: "Word problems", text: "2 real-life word problems solved step by step, with how to set up the equation" },
      { label: "Proof", text: "The main proof / derivation step by step, explaining why each step is true" },
      { label: "Formula tricks", text: "Key formulas with when to use each one, one quick example per formula and a shortcut trick" },
    ],
    science: [
      { label: "Real life", text: "Explain with everyday real-life examples and describe the diagram clearly, then 3 likely board questions" },
      { label: "Equations / numericals", text: "Key equations or formulas with 2 numericals solved step by step" },
      { label: "Activity / experiment", text: "The textbook activity or experiment: aim, what we do, what we observe and the conclusion" },
      { label: "Diagram", text: "How to draw and label the important diagram for full marks" },
    ],
    social: [
      { label: "Key points", text: "Key points, important terms and dates to remember, then 3 likely board questions with short answers" },
      { label: "Story way", text: "Causes, main events and effects explained as a simple story, with a quick recap" },
      { label: "Map work", text: "Map-work practice for this chapter: places, rivers and regions to mark" },
      { label: "Timeline", text: "Important dates and events as a timeline to remember easily" },
    ],
    english: [
      { label: "Summary", text: "Easy summary of the chapter, main characters and the theme / message" },
      { label: "Q&A", text: "3 likely board questions with model answers and how to write them for full marks" },
      { label: "Word meanings", text: "Difficult words with meanings and important lines explained" },
      { label: "Grammar", text: "The grammar topic from this unit with rules, examples and exam practice" },
    ],
    language: [
      { label: "Poem meaning", text: "Line-by-line meaning (bhavam) of the poem or lesson in simple words, with the poet's message" },
      { label: "Story summary", text: "The story told simply: characters, places, what happens and the moral" },
      { label: "Grammar", text: "The grammar topic (vyakaranam) from this lesson with rules, examples and exam practice" },
      { label: "Q&A", text: "Likely exam questions with model answers for full marks" },
    ],
  };
  const hot: FocusHint[] = [
    { label: "🔥 Most important questions", text: "Most important questions for the board exam from this chapter, with answers", hot: true },
    { label: "🔥 Previous year questions", text: "Previous years' board exam questions from this chapter solved step by step", hot: true },
    { label: "🔥 Tricks & shortcuts", text: "Easy tricks, shortcuts and memory tips to remember this chapter", hot: true },
    { label: "🔥 Mistakes that cost marks", text: "Common mistakes that cost marks in this chapter and how to avoid them", hot: true },
  ];
  const long: FocusHint[] = [
    { label: "🔥 One-shot full chapter", text: "The full chapter in one shot — every concept with an example and exam questions", hot: true },
    { label: "Quick revision", text: "Quick revision for board exams — all key results with one exam question each" },
  ];
  const list = [...common, ...(bySubject[group] ?? []), ...hot];
  // Whole-chapter videos only fit longer durations.
  return minutes <= 5 ? list : [...list, ...long];
}

// Advice for the picked ideas + duration (more views, what students expect).
function ideasAdvice(picked: FocusHint[], minutes: number): string[] {
  const out: string[] = [];
  const n = picked.length;
  if (n === 0) return ["💡 Students search most for 🔥 ideas — pick 1–2 of them with one teaching idea."];
  const per = minutes / n;
  if (per < 2.5) out.push(`⚠ ${n} ideas in ${minutes} min is rushed — pick ${Math.max(1, Math.floor(minutes / 3))} or raise the duration.`);
  if (picked.some((h) => h.label.includes("One-shot")) && minutes < 12)
    out.push("⚠ A one-shot chapter needs 12–15 min; shorter videos should cover one sub-topic.");
  if (!picked.some((h) => h.hot))
    out.push("💡 Add one 🔥 idea (e.g. Most important questions) — titles with it get more clicks.");
  if (picked.some((h) => h.hot) && picked.some((h) => !h.hot) && per >= 2.5)
    out.push("✅ Good mix: teaching + exam focus is what students watch to the end.");
  if (picked.some((h) => h.label.includes("Previous year")))
    out.push("💡 Put “Previous year questions” and the exam year in the title when you publish.");
  return out;
}

const defaultClass = (classes: readonly string[]) => classes.find((c) => c.includes("10")) ?? classes[0];

const LANGUAGE_NAMES: Record<string, string> = {
  "te-IN": "Telugu",
  "en-IN": "English",
  "en-US": "English",
  en: "English",
  te: "Telugu",
};

function claudePrompt(
  languageName: string,
  minutes: number = 10,
  channelStyle: string = "",
  styleImageDesc: string = ""
) {
  const totalWords = Math.round((Number(minutes) || 10) * 130);
  const rules = [
    `- Write the narration in ${languageName}. Write the visual prompts in English.`,
    `- Total length: about ${totalWords} words of narration in total (roughly ${minutes} minutes when spoken).`,
    `- Split it into scenes of about 35-45 narration words each (roughly 20 seconds per scene).`,
    `- Start with a strong hook in Scene 1. Short, clear sentences. Documentary tone.`,
    `- Visual consistency (VERY IMPORTANT — every scene must look like frames from ONE film):`,
    `  * First choose ONE shared style recipe for the whole video (era + colour palette + lighting + medium, e.g. "sepia-toned photorealistic historical reenactment, soft morning light, muted earthy palette, 35mm film grain") and repeat those EXACT style words at the end of EVERY visual prompt.`,
    `  * Repeat the key subjects, place names and people VERBATIM in every visual prompt they appear in (identical wording each time, never synonyms) so they stay consistent across scenes.`,
    `  * Each visual prompt = ONE concrete moment: specific subject + action + setting + era + lighting detail. Photorealistic, cinematic, historically accurate, no text, no watermarks.`,
  ];
  const lock = (channelStyle || "").trim();
  const desc = (styleImageDesc || "").trim();
  if (lock) {
    rules.push(
      `  * Use this channel visual style in EVERY visual prompt, word for word: "${lock}"`
    );
  } else if (desc) {
    rules.push(
      `  * Match this reference look in EVERY visual prompt: ${desc.slice(0, 600)}`
    );
  }
  rules.push(`- No financial or medical advice.`);
  return `Write a YouTube documentary narration script about: <paste your topic here>

Rules:
${rules.join("\n")}

Reply in EXACTLY this format and nothing else:

Scene 1
Narration: <narration text for scene 1>
Visual prompt: <one-line English image/video prompt for scene 1>

Scene 2
Narration: <narration text for scene 2>
Visual prompt: <one-line English image/video prompt for scene 2>`;
}

export default function NewVideoPage() {
  const router = useRouter();
  const [channels, setChannels] = useState<Channel[]>([]);
  const [loadingChannels, setLoadingChannels] = useState(true);
  const [channelId, setChannelId] = useState("");
  const [mode, setMode] = useState<"auto" | "manual" | "lesson" | "facts">("auto");
  // Facts video: countdown of N facts (stories of ~fSeconds each) in the
  // narrator's voice, with the creator's recorded clips; Telugu-English or English.
  const [fCount, setFCount] = useState(7);
  const [fSeconds, setFSeconds] = useState(DEFAULT_FACT_SECONDS);
  const [fRecent, setFRecent] = useState(false);
  const [fQuiz, setFQuiz] = useState(true);
  const [fLang, setFLang] = useState<"te-IN" | "en-IN">("te-IN");
  const [hostClips, setHostClips] = useState<HostClip[]>([]);
  // Lesson fields (board-slide educational video)
  // Lessons are made in English by default (Telugu still available).
  const [lLang, setLLang] = useState<"en-IN" | "te-IN">("en-IN");
  const [lSyllabus, setLSyllabus] = useState<Syllabus>("cbse");
  const [lClass, setLClass] = useState<string>("Class 10");
  const [lSubject, setLSubject] = useState<string>("Mathematics");
  const [lChapter, setLChapter] = useState("");
  const [lMinutes, setLMinutes] = useState(10);
  const [lTheme, setLTheme] = useState<"colour" | "whiteboard" | "board">("colour");
  // Facts videos: full-screen pictures (documentary look) or one of the boards.
  const [fTheme, setFTheme] = useState<"pictures" | "colour" | "whiteboard" | "board">("pictures");
  const [lTeacher, setLTeacher] = useState<TeacherKind>("female");
  const [lVoice, setLVoice] = useState(voiceKey(DEFAULT_TEACHER_VOICE.female));
  const [lPace, setLPace] = useState(1.0);
  // Teacher voice test: "" idle, "loading", "playing".
  const [voiceTest, setVoiceTest] = useState<"" | "loading" | "playing">("");
  const testAudio = useRef<HTMLAudioElement | null>(null);
  const testCache = useRef(new Map<string, string>());
  const [topic, setTopic] = useState("");
  const [targetMinutes, setTargetMinutes] = useState(12);
  // Manual fields
  const [mTitle, setMTitle] = useState("");
  const [mMinutes, setMMinutes] = useState(10);
  const [mScript, setMScript] = useState("");
  const [mDescription, setMDescription] = useState("");
  const [mTags, setMTags] = useState("");
  const [wordsPerScene, setWordsPerScene] = useState(40);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const loadChannels = useCallback(async () => {
    setLoadingChannels(true);
    setError(null);
    try {
      const res = await fetch(`${API}/channels`);
      if (!res.ok) throw new Error(`API error ${res.status}`);
      const chs: Channel[] = await res.json();
      setChannels(chs);
      const paramId = Number(new URLSearchParams(window.location.search).get("channel_id"));
      if (paramId && chs.some((c) => c.id === paramId)) setChannelId(String(paramId));
      else if (chs.length > 0) setChannelId(String(chs[0].id));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load channels");
    } finally {
      setLoadingChannels(false);
    }
  }, []);

  useEffect(() => {
    loadChannels();
  }, [loadChannels]);

  useEffect(() => {
    if (mode !== "facts" || !channelId) return;
    let live = true;
    fetchHostClips(channelId).then((c) => live && setHostClips(c));
    return () => {
      live = false;
    };
  }, [mode, channelId]);
  // Narration = facts × seconds + hook/recap; the creator's clips play on top.
  const factsVoiceMinutes = voiceMins(fCount, fSeconds);
  const factsClipSeconds = (() => {
    const mine = hostClips.filter((c) => c.lang === (fLang === "en-IN" ? "en" : "te"));
    const one = (slot: HostClip["slot"]) => {
      const l = mine.filter((c) => c.slot === slot);
      return l.length ? l.reduce((a, c) => a + c.duration, 0) / l.length : 0;
    };
    // Same plan as the server (services/host_clips.engage_after): after fact 2, then every 3rd.
    const nEngage = mine.filter((c) => c.slot === "engage").length;
    const engage = Math.min(Math.ceil(Math.max(0, fCount - 2) / 3), nEngage * 2);
    return one("intro") + one("outro") + engage * one("engage");
  })();

  // Saved New Video settings (per channel): loaded when the channel changes.
  const [settingsMsg, setSettingsMsg] = useState<string | null>(null);
  useEffect(() => {
    if (!channelId) return;
    let live = true;
    fetch(`${API}/channels/${channelId}/video-defaults`)
      .then((r) => (r.ok ? r.json() : { defaults: {} }))
      .then(({ defaults: d }) => {
        if (!live || !d || typeof d !== "object") return;
        if (["auto", "manual", "lesson", "facts"].includes(d.mode)) setMode(d.mode);
        const f = d.facts || {};
        if (f.lang === "te-IN" || f.lang === "en-IN") setFLang(f.lang);
        if (typeof f.count === "number") setFCount(f.count);
        if (typeof f.seconds === "number") setFSeconds(f.seconds);
        if (typeof f.recent === "boolean") setFRecent(f.recent);
        if (typeof f.quiz === "boolean") setFQuiz(f.quiz);
        if (["pictures", "colour", "whiteboard", "board"].includes(f.theme)) setFTheme(f.theme);
        const l = d.lesson || {};
        if (l.lang === "te-IN" || l.lang === "en-IN") setLLang(l.lang);
        if (l.syllabus) setLSyllabus(l.syllabus);
        if (l.class) setLClass(l.class);
        if (l.subject) setLSubject(l.subject);
        if (typeof l.minutes === "number") setLMinutes(l.minutes);
        if (l.teacher) setLTeacher(l.teacher);
        const v = d.voice || {};
        if (["colour", "whiteboard", "board"].includes(v.theme)) setLTheme(v.theme);
        if (typeof v.voice === "string") setLVoice(v.voice);
        if (typeof v.pace === "number") setLPace(v.pace);
        if (typeof d.auto_minutes === "number") setTargetMinutes(d.auto_minutes);
      })
      .catch(() => {});
    return () => {
      live = false;
    };
  }, [channelId]);

  const saveSettings = async () => {
    setSettingsMsg(null);
    const defaults = {
      mode,
      facts: { lang: fLang, count: fCount, seconds: fSeconds, recent: fRecent, quiz: fQuiz, theme: fTheme },
      lesson: { lang: lLang, syllabus: lSyllabus, class: lClass, subject: lSubject, minutes: lMinutes, teacher: lTeacher },
      voice: { theme: lTheme, voice: lVoice, pace: lPace },
      auto_minutes: targetMinutes,
    };
    try {
      const r = await fetch(`${API}/channels/${channelId}/video-defaults`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ defaults }),
      });
      if (!r.ok) throw new Error(await errText(r, `Save failed (${r.status})`));
      setSettingsMsg("✓ Saved — this channel opens with these settings");
    } catch (e) {
      setSettingsMsg(e instanceof Error ? e.message : "Save failed");
    }
    setTimeout(() => setSettingsMsg(null), 4000);
  };

  const selectedChannel = channels.find((c) => String(c.id) === channelId);
  const languageName = LANGUAGE_NAMES[selectedChannel?.language || ""] || selectedChannel?.language || "English";

  const preview = useMemo(() => {
    const words = mScript.trim() ? mScript.trim().split(/\s+/).filter(Boolean) : [];
    const headings = (mScript.match(/scene\s*\d+/gi) || []).length;
    const narrationLabels = (mScript.match(/narration\s*:/gi) || []).length;
    const isSceneFormat = headings > 0 || narrationLabels > 0;
    const scenes = isSceneFormat
      ? headings || narrationLabels
      : words.length
        ? Math.max(1, Math.ceil(words.length / wordsPerScene))
        : 0;
    const secs = Math.round((words.length / 130) * 60);
    const duration = `${Math.floor(secs / 60)}:${String(secs % 60).padStart(2, "0")}`;
    return { wordCount: words.length, isSceneFormat, scenes, duration };
  }, [mScript, wordsPerScene]);

  // ~130 spoken words per minute at pace 1.0 (documentary narration pace).
  const autoWords = Math.round((Number(targetMinutes) || 12) * 130);
  const manualTargetWords = Math.round((Number(mMinutes) || 10) * 130);

  const copyClaudePrompt = async () => {
    const text = claudePrompt(
      languageName,
      Number(mMinutes) || 10,
      selectedChannel?.visual_style_prompt || "",
      selectedChannel?.style_image_desc || ""
    );
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      const ta = document.createElement("textarea");
      ta.value = text;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      document.body.removeChild(ta);
    }
    setCopied(true);
    setTimeout(() => setCopied(false), 2500);
  };

  const stopVoiceTest = () => {
    testAudio.current?.pause();
    testAudio.current = null;
    setVoiceTest("");
  };

  // Play a short sample of the chosen teacher voice (or the channel's voice).
  const testTeacherVoice = async () => {
    if (voiceTest) return stopVoiceTest();
    const ch = channels.find((c) => String(c.id) === channelId);
    const v = parseVoiceKey(lVoice);
    const body = {
      voice_id: v ? v.id : ch?.voice_id || null,
      tts_model: v ? v.model : ch?.tts_model || null,
      tts_pace: v ? lPace : ch?.tts_pace || 1.0,
      language: mode === "facts" ? fLang : lLang,
      text:
        mode === "facts"
          ? fLang === "en-IN"
            ? "Did you know your body has a bone that is not connected to any other bone? Stay till number one!"
            : "మన body లో ఒక bone ఉంది, అది ఏ bone తో కూడా connect అవ్వదు! అది ఏదో తెలుసా?"
          : lLang === "en-IN"
          ? "Hello students! Today we will learn this chapter step by step. Watch the board carefully."
          : null,
    };
    const key = JSON.stringify(body);
    setError(null);
    let src = testCache.current.get(key);
    if (!src) {
      setVoiceTest("loading");
      try {
        const res = await fetch(`${API}/channels/voice-preview`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: key,
        });
        if (!res.ok) throw new Error(await errText(res, `Voice test failed (${res.status})`));
        const d = await res.json();
        src = `data:${d.content_type || "audio/wav"};base64,${d.audio_base64}`;
        testCache.current.set(key, src);
      } catch (e) {
        setError(e instanceof Error ? e.message : "Voice test failed");
        setVoiceTest("");
        return;
      }
    }
    const audio = new Audio(src);
    testAudio.current = audio;
    audio.onended = () => stopVoiceTest();
    setVoiceTest("playing");
    audio.play().catch(() => stopVoiceTest());
  };

  const errText = async (res: Response, fallback: string) => {
    try {
      const b = await res.json();
      if (b?.detail) return String(b.detail);
    } catch {}
    return fallback;
  };

  const submit = async (ev: React.FormEvent) => {
    ev.preventDefault();
    setSaving(true);
    setError(null);
    try {
      if (mode === "facts") {
        if (!topic.trim()) throw new Error("Enter the facts topic (e.g. Human body facts that sound fake).");
        const voice = parseVoiceKey(lVoice);
        const res = await fetch(`${API}/videos`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            channel_id: Number(channelId),
            topic: topic.trim(),
            kind: "lesson",
            lesson_format: "facts",
            facts_count: fCount,
            fact_seconds: fSeconds,
            recent: fRecent,
            quiz: fQuiz,
            language: fLang,
            voice_model: voice?.model ?? null,
            voice_id: voice?.id ?? null,
            voice_pace: voice ? lPace : null,
            target_minutes: factsVoiceMinutes,
            subject: "Amazing Facts",
            theme: fTheme,
            teacher: "none",
            target_words: lessonWords(factsVoiceMinutes, fLang, voice ? lPace : 1),
          }),
        });
        if (!res.ok) throw new Error(await errText(res, `Create failed (${res.status})`));
        const v = await res.json();
        router.push(`/videos/${v.id}`);
      } else if (mode === "lesson") {
        if (!topic.trim() && !lChapter) throw new Error("Pick a chapter or enter the topic to teach.");
        const voice = parseVoiceKey(lVoice);
        const fullTopic = lChapter
          ? `${lChapter} (${lLang === "en-IN" && lSyllabus === "cbse" ? "CBSE/NCERT" : interYear(lClass) ? "AP/TS Intermediate" : "AP/TS SSC"} ${lClass} ${lSubject})${topic.trim() ? ` — ${topic.trim()}` : ""}`
          : topic.trim();
        const res = await fetch(`${API}/videos`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            channel_id: Number(channelId),
            topic: fullTopic,
            kind: "lesson",
            language: lLang,
            syllabus: lLang === "te-IN" ? "ap_ts" : lSyllabus,
            voice_model: voice?.model ?? null,
            voice_id: voice?.id ?? null,
            voice_pace: voice ? lPace : null,
            target_minutes: Number(lMinutes) || 10,
            class_name: lClass,
            subject: lSubject,
            theme: lTheme,
            teacher: lTeacher,
            // The server turns minutes into a word target (language + voice speed).
            target_words: lessonWords(Number(lMinutes) || 10, lLang, voice ? lPace : 1),
          }),
        });
        if (!res.ok) throw new Error(await errText(res, `Create failed (${res.status})`));
        const v = await res.json();
        router.push(`/videos/${v.id}`);
      } else if (mode === "auto") {
        const res = await fetch(`${API}/videos`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            channel_id: Number(channelId),
            topic,
            target_words: Math.round((Number(targetMinutes) || 12) * 130),
          }),
        });
        if (!res.ok) throw new Error(await errText(res, `Create failed (${res.status})`));
        const v = await res.json();
        router.push(`/videos/${v.id}`);
      } else {
        if (!mTitle.trim()) throw new Error("Please give the video a title (any working title is fine).");
        if (preview.wordCount < 20)
          throw new Error("Script is too short — paste at least about 20 words of narration.");
        const res = await fetch(`${API}/videos/manual`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            channel_id: Number(channelId),
            title: mTitle.trim(),
            description: mDescription.trim() || null,
            tags: mTags.split(",").map((t) => t.trim()).filter(Boolean),
            script: mScript,
            words_per_scene: Number(wordsPerScene),
          }),
        });
        if (!res.ok) throw new Error(await errText(res, `Create failed (${res.status})`));
        const v = await res.json();
        // Script is already ready — land straight on Scenes to generate voice + visuals.
        router.push(`/videos/${v.id}?tab=scenes`);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to create video");
      setSaving(false);
    }
  };

  const lbl = "mb-1 block text-[11px] font-bold uppercase tracking-wide text-slate-500";
  const field =
    "w-full rounded-lg border border-gray-300 bg-white px-2.5 py-1.5 text-sm focus:border-indigo-400 focus:outline-none focus:ring-2 focus:ring-indigo-100";
  const card = "rounded-xl border border-gray-100 bg-white p-3 shadow-sm";
  const chip = (active: boolean) =>
    `rounded-full border px-2.5 py-1 text-xs font-semibold ${
      active ? "border-indigo-500 bg-indigo-50 text-indigo-700" : "border-gray-300 bg-white hover:border-indigo-300"
    }`;
  const segBtn = (active: boolean) =>
    `flex-1 rounded-lg px-3 py-1.5 text-sm font-bold transition ${
      active ? "bg-white text-indigo-700 shadow-sm" : "text-slate-500 hover:text-slate-800"
    }`;

  return (
    <div className="mx-auto w-full max-w-5xl p-4">
      <div className="mb-4 flex items-center justify-between">
        <h1 className="text-xl font-extrabold tracking-tight text-slate-900">➕ New video</h1>
        <Link href="/videos" className="text-sm font-semibold text-indigo-600 hover:underline">
          ← Videos
        </Link>
      </div>

      {loadingChannels ? (
        <p>Loading channels…</p>
      ) : channels.length === 0 ? (
        <div className="rounded-xl border bg-white p-6 text-center text-gray-500">
          <p>You need a channel first.</p>
          {error && <p className="mt-2 text-sm text-red-600">{error}</p>}
          <div className="mt-3 flex justify-center gap-2">
            <button onClick={loadChannels} className="rounded-lg border px-4 py-2 text-sm hover:bg-gray-100">
              Retry
            </button>
            <Link
              href="/channels"
              className="rounded-lg bg-gradient-to-r from-indigo-500 to-violet-500 px-4 py-2 text-sm font-bold text-white"
            >
              Create a channel
            </Link>
          </div>
        </div>
      ) : (
        <form onSubmit={submit} className="space-y-3">
          {/* Channel + mode — one row */}
          <div className={`${card} grid gap-3 sm:grid-cols-2`}>
            <div>
              <label className={lbl} title="Voice, language, watermark and music defaults come from the channel.">
                Channel
              </label>
              <select className={field.replace("text-sm", "text-base")} value={channelId} onChange={(e) => setChannelId(e.target.value)} required>
                {channels.map((ch) => (
                  <option key={ch.id} value={ch.id}>
                    {ch.name} ({ch.language})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className={lbl}>Script</label>
              <div className="flex gap-1 rounded-xl bg-slate-100 p-1">
                <button
                  type="button"
                  onClick={() => setMode("auto")}
                  className={segBtn(mode === "auto")}
                  title="Claude writes the script + scenes from your topic (uses API credits)"
                >
                  🤖 Automated
                </button>
                <button
                  type="button"
                  onClick={() => setMode("manual")}
                  className={segBtn(mode === "manual")}
                  title="Paste your own script — scenes created instantly, no API credits"
                >
                  ✍️ Manual
                </button>
                <button
                  type="button"
                  onClick={() => setMode("lesson")}
                  className={segBtn(mode === "lesson")}
                  title="Board-style lesson: points and maths steps appear one by one, in sync with the voice"
                >
                  📐 Lesson
                </button>
                <button
                  type="button"
                  onClick={() => setMode("facts")}
                  className={segBtn(mode === "facts")}
                  title="Countdown facts video: 90-120 s stories in your voice over pictures, with your recorded clips (Telugu-English or English)"
                >
                  💡 Facts
                </button>
              </div>
            </div>
          </div>

          {mode === "lesson" || mode === "facts" ? (
            <div className={`${card} space-y-3`}>
              {mode === "facts" && (
                <FactsFields
                  topic={topic}
                  setTopic={setTopic}
                  lang={fLang}
                  setLang={setFLang}
                  count={fCount}
                  setCount={setFCount}
                  seconds={fSeconds}
                  setSeconds={setFSeconds}
                  recent={fRecent}
                  setRecent={setFRecent}
                  quiz={fQuiz}
                  setQuiz={setFQuiz}
                  words={lessonWords(factsVoiceMinutes, fLang, lVoice ? lPace : 1)}
                  clipSeconds={factsClipSeconds}
                  clips={hostClips}
                  channelId={channelId}
                />
              )}
              {mode === "lesson" && (<>
              <p className="text-xs text-gray-500">
                Claude writes a board lesson (concept → worked examples step by step → common mistakes → practice →
                summary). Each point appears on the board exactly when the voice says it. Slides are free — no AI images.
              </p>
              <div>
                <label className={lbl}>Language</label>
                <div className="flex gap-1 rounded-xl bg-slate-100 p-1">
                  {(
                    [
                      ["en-IN", "🇬🇧 English"],
                      ["te-IN", "తెలుగు Telugu"],
                    ] as const
                  ).map(([lv, label]) => (
                    <button
                      key={lv}
                      type="button"
                      onClick={() => {
                        setLLang(lv);
                        const o = lessonOpts(lv, lSyllabus);
                        setLClass(defaultClass(o.classes));
                        setLSubject(o.subjects[0]);
                        setLChapter("");
                      }}
                      className={segBtn(lLang === lv)}
                      title={
                        lv === "en-IN"
                          ? "Board, voice, subtitles and PDF notes in simple classroom English"
                          : "Telugu board and voice (PDF notes are English-only for now)"
                      }
                    >
                      {label}
                    </button>
                  ))}
                </div>
              </div>
              {lLang === "en-IN" && (
                <div>
                  <label className={lbl}>Syllabus</label>
                  <div className="flex gap-1 rounded-xl bg-slate-100 p-1">
                    {(
                      [
                        ["cbse", "📘 CBSE (NCERT)"],
                        ["ap_ts", "🏫 AP / TS SSC"],
                      ] as const
                    ).map(([sv, label]) => (
                      <button
                        key={sv}
                        type="button"
                        onClick={() => {
                          setLSyllabus(sv);
                          const o = lessonOpts(lLang, sv);
                          setLClass(defaultClass(o.classes));
                          setLSubject(o.subjects[0]);
                          setLChapter("");
                        }}
                        className={segBtn(lSyllabus === sv)}
                        title={
                          sv === "cbse"
                            ? "Claude follows the CBSE syllabus and NCERT textbooks; pick a chapter from the list"
                            : "Claude follows the Andhra Pradesh / Telangana SSC (SCERT) syllabus"
                        }
                      >
                        {label}
                      </button>
                    ))}
                  </div>
                </div>
              )}
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className={lbl}>Class</label>
                  <select
                    className={field.replace("text-sm", "text-base")}
                    value={lClass}
                    onChange={(e) => {
                      const cls = e.target.value;
                      setLClass(cls);
                      setLChapter("");
                      // Inter <-> school switches the subject list: keep the subject if it still exists.
                      const subs = lessonOpts(lLang, lSyllabus, cls).subjects;
                      if (!subs.includes(lSubject)) setLSubject(subs[0]);
                    }}
                  >
                    {lessonOpts(lLang, lSyllabus).classes.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className={lbl} title="The pilot is tuned for Maths; other subjects work as points-and-steps lessons too.">
                    Subject
                  </label>
                  <select
                    className={field.replace("text-sm", "text-base")}
                    value={lSubject}
                    onChange={(e) => {
                      setLSubject(e.target.value);
                      setLChapter("");
                    }}
                  >
                    {lessonOpts(lLang, lSyllabus, lClass).subjects.map((s) => (
                      <option key={s} value={s}>
                        {s}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
              </>)}
              <div>
                <label className={lbl}>Board style</label>
                {mode === "facts" && (
                  <div className="mb-1 flex gap-1 rounded-xl bg-slate-100 p-1">
                    <button
                      type="button"
                      onClick={() => setFTheme("pictures")}
                      className={segBtn(fTheme === "pictures")}
                      title="Like the big Telugu facts channels: every line shows a full-screen picture that slowly zooms, with a bold caption on top"
                    >
                      🖼 Full-screen pictures
                    </button>
                    <button
                      type="button"
                      onClick={() => setFTheme(lTheme)}
                      className={segBtn(fTheme !== "pictures")}
                      title="Points written on a board, with the picture beside them"
                    >
                      📝 Board (pick below)
                    </button>
                  </div>
                )}
                {mode === "facts" && fTheme === "pictures" ? (
                  <p className="text-xs text-slate-500">
                    Each fact gets 3–4 pictures that fill the screen and slowly zoom, with the headline and a short
                    caption on top. More pictures = a little more AI image time while slides build.
                  </p>
                ) : (
                <div className="flex gap-1 rounded-xl bg-slate-100 p-1">
                  <button
                    type="button"
                    onClick={() => {
                      setLTheme("whiteboard");
                      if (mode === "facts") setFTheme("whiteboard");
                    }}
                    className={segBtn(lTheme === "whiteboard")}
                    title="Handwriting fonts; a marker pen writes each point while the voice speaks"
                  >
                    ✍️ Whiteboard · handwriting
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setLTheme("colour");
                      if (mode === "facts") setFTheme("colour");
                    }}
                    className={segBtn(lTheme === "colour")}
                    title="Dark glowing board, every point in its own bright colour, handwritten by a marker pen"
                  >
                    🌈 Colourful
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setLTheme("board");
                      if (mode === "facts") setFTheme("board");
                    }}
                    className={segBtn(lTheme === "board")}
                    title="Green chalkboard with clean fonts; points appear instantly"
                  >
                    🟩 Chalkboard
                  </button>
                </div>
                )}
              </div>
              <div>
                <label
                  className={lbl}
                  title="A cartoon teacher stands in the corner and talks along with the voice. Every scene is spoken in the chosen voice — Madam lists female voices, Sir male ones. Change both later in the editor's Teacher row."
                >
                  {mode === "facts" ? "Narrator voice" : "Animated teacher · voice"}
                </label>
                <div className="flex flex-wrap items-center gap-2">
                  {mode === "lesson" && (
                  <div className="flex min-w-[18rem] flex-1 gap-1 rounded-xl bg-slate-100 p-1">
                    {(
                      [
                        ["female", "👩‍🏫 Madam"],
                        ["male", "👨‍🏫 Sir"],
                        ["none", "No teacher"],
                      ] as const
                    ).map(([v, label]) => (
                      <button
                        key={v}
                        type="button"
                        onClick={() => {
                          setLTeacher(v);
                          if (!voiceFitsTeacher(parseVoiceKey(lVoice), v)) {
                            stopVoiceTest();
                            setLVoice(voiceKey(DEFAULT_TEACHER_VOICE[v]));
                          }
                        }}
                        className={segBtn(lTeacher === v)}
                      >
                        {label}
                      </button>
                    ))}
                  </div>
                  )}
                  <select
                    className="w-48 rounded-lg border border-gray-300 bg-white px-2 py-1.5 text-sm focus:border-indigo-400 focus:outline-none focus:ring-2 focus:ring-indigo-100"
                    value={lVoice}
                    onChange={(e) => {
                      stopVoiceTest();
                      setLVoice(e.target.value);
                    }}
                    title="Teacher voice for every scene"
                  >
                    <option value="">🎙 Channel voice</option>
                    {teacherVoiceGroups(mode === "facts" ? "none" : lTeacher).map((g) => (
                      <optgroup key={g.model} label={g.label}>
                        {g.voices.map((v) => (
                          <option key={v.id} value={`${g.model}|${v.id}`}>
                            {v.gender === "Female" ? "♀" : "♂"} {v.label}
                            {v.recommended ? " ★" : ""}
                          </option>
                        ))}
                      </optgroup>
                    ))}
                  </select>
                  <select
                    className="w-28 rounded-lg border border-gray-300 bg-white px-2 py-1.5 text-sm focus:border-indigo-400 focus:outline-none focus:ring-2 focus:ring-indigo-100 disabled:bg-gray-50 disabled:text-gray-400"
                    value={lPace}
                    disabled={!lVoice}
                    onChange={(e) => {
                      stopVoiceTest();
                      setLPace(Number(e.target.value));
                    }}
                    title={lVoice ? "Speaking speed — slower is easier for students to follow" : "Pick a voice to set its speed"}
                  >
                    {LESSON_PACES.map((p) => (
                      <option key={p} value={p}>
                        {paceLabel(p)}
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    onClick={testTeacherVoice}
                    disabled={voiceTest === "loading"}
                    className="rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-sm font-bold text-slate-600 hover:border-indigo-300 hover:text-indigo-700 disabled:opacity-60"
                    title="Hear a short sample of this voice"
                  >
                    {voiceTest === "loading" ? "Generating…" : voiceTest === "playing" ? "⏹ Stop" : "🔊 Test"}
                  </button>
                </div>
              </div>
              {mode === "lesson" && (<>
              {lessonChapters(lLang, lSyllabus, lClass, lSubject).length > 0 && (
                <div>
                  <label className={lbl}>
                    Chapter (
                    {lLang === "en-IN" && lSyllabus === "cbse"
                      ? "CBSE · NCERT"
                      : interYear(lClass)
                      ? "AP / TS Intermediate"
                      : "AP / TS SSC · SCERT"}
                    )
                  </label>
                  <select
                    className={field.replace("text-sm", "text-base")}
                    value={lChapter}
                    onChange={(e) => setLChapter(e.target.value)}
                  >
                    <option value="">— Pick a chapter, or type a topic below —</option>
                    {lessonChapters(lLang, lSyllabus, lClass, lSubject).map((g, gi) => {
                      const opts = g.chapters.map((c, i) => {
                        const numbered = !g.book || !!g.numbered;
                        const value = chapterValue(c, i, numbered);
                        return (
                          <option key={`${gi}-${value}`} value={value}>
                            {numbered ? `${i + 1}. ${c}` : c}
                          </option>
                        );
                      });
                      return g.book ? (
                        <optgroup key={gi} label={g.book}>
                          {opts}
                        </optgroup>
                      ) : (
                        opts
                      );
                    })}
                  </select>
                </div>
              )}
              <div>
                <label className={lbl}>{lChapter ? "Focus within the chapter (optional)" : "Chapter / topic"}</label>
                <textarea
                  className={field.replace("text-sm", "text-[17px] leading-relaxed")}
                  rows={2}
                  placeholder={
                    lChapter
                      ? "e.g. only solving by factorisation — leave empty to teach the chapter's core ideas"
                      : lLang === "en-IN"
                      ? "e.g. Quadratic equations — solving by factorisation"
                      : "e.g. వర్గ సమీకరణాలు — కారణాంక పద్ధతి ద్వారా సాధన (Quadratic equations by factorisation)"
                  }
                  value={topic}
                  onChange={(e) => setTopic(e.target.value)}
                  required={!lChapter}
                />
                {lChapter && (() => {
                  const mins = Number(lMinutes) || 10;
                  const hints = focusHints(lSubject, mins);
                  const parts = topic.split(";").map((t) => t.trim()).filter(Boolean);
                  const picked = hints.filter((h) => parts.includes(h.text));
                  const toggle = (h: FocusHint) => {
                    const next = parts.includes(h.text) ? parts.filter((t) => t !== h.text) : [...parts, h.text];
                    setTopic(next.join("; "));
                  };
                  return (
                    <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                      <span className="text-xs font-semibold text-slate-500">Ideas (pick one or more):</span>
                      {hints.map((h) => (
                        <button
                          key={h.label}
                          type="button"
                          onClick={() => toggle(h)}
                          className={chip(parts.includes(h.text))}
                          title={h.text}
                        >
                          {parts.includes(h.text) ? "✓ " : ""}
                          {h.label}
                        </button>
                      ))}
                      <div className="w-full space-y-0.5 text-sm">
                        {ideasAdvice(picked, mins).map((a) => (
                          <p
                            key={a}
                            className={
                              a.startsWith("⚠") ? "text-amber-700" : a.startsWith("✅") ? "text-emerald-700" : "text-slate-600"
                            }
                          >
                            {a}
                          </p>
                        ))}
                      </div>
                      <span className="w-full text-xs text-gray-500">
                        Click again to remove an idea. You can edit the box too (e.g. name a sub-topic or an exercise).
                      </span>
                    </div>
                  );
                })()}
              </div>
              <div>
                <label className={lbl}>Target duration</label>
                <div className="flex flex-wrap items-center gap-1.5">
                  <input
                    type="number"
                    min={3}
                    max={25}
                    step={1}
                    value={lMinutes}
                    onChange={(e) => setLMinutes(Number(e.target.value))}
                    className={`${field} w-20`}
                  />
                  <span className="mr-1 text-sm text-gray-500">min</span>
                  {[3, 5, 8, 10, 12, 15].map((m) => (
                    <button type="button" key={m} onClick={() => setLMinutes(m)} className={chip(Number(lMinutes) === m)}>
                      {m}
                    </button>
                  ))}
                  <span className="ml-auto text-xs text-gray-400">
                    ≈ {lessonWords(Number(lMinutes) || 10, lLang, lVoice ? lPace : 1)} spoken words · at least{" "}
                    {Number(lMinutes) || 10} min
                  </span>
                </div>
              </div>
              </>)}
            </div>
          ) : mode === "auto" ? (
            <div className={`${card} space-y-3`}>
              <p className="text-xs text-gray-500">
                Claude writes the script + scenes from your topic (uses API credits).
              </p>
              <div>
                <label className={lbl}>Topic</label>
                <textarea
                  className={field.replace("text-sm", "text-[17px] leading-relaxed")}
                  rows={3}
                  placeholder="What should this video be about?"
                  value={topic}
                  onChange={(e) => setTopic(e.target.value)}
                  required
                />
              </div>
              <div>
                <label className={lbl}>Target duration</label>
                <div className="flex flex-wrap items-center gap-1.5">
                  <input
                    type="number"
                    min={1}
                    max={30}
                    step={0.5}
                    value={targetMinutes}
                    onChange={(e) => setTargetMinutes(Number(e.target.value))}
                    className={`${field} w-20`}
                  />
                  <span className="mr-1 text-sm text-gray-500">min</span>
                  {[5, 8, 10, 12, 15, 20].map((m) => (
                    <button type="button" key={m} onClick={() => setTargetMinutes(m)} className={chip(Number(targetMinutes) === m)}>
                      {m}
                    </button>
                  ))}
                  <span
                    className="ml-auto text-xs text-gray-400"
                    title="Converted internally at ~130 words per spoken minute"
                  >
                    ≈ {autoWords} words · ≈ {Math.round(autoWords / 20)} scenes
                  </span>
                </div>
              </div>
            </div>
          ) : (
            <div className="grid gap-3 lg:grid-cols-5">
              {/* Left: the script */}
              <div className={`${card} space-y-2 lg:col-span-3`}>
                <div>
                  <label className={lbl}>Title</label>
                  <Input
                    className="w-full rounded-md border border-gray-300 px-2.5 py-1.5 text-lg"
                    placeholder="Working title — generate a viral/SEO title later in the editor"
                    value={mTitle}
                    onChange={(e) => setMTitle(e.target.value)}
                  />
                </div>
                <div>
                  <label className={lbl}>Your script</label>
                  <textarea
                    className={field.replace("text-sm", "text-[17px] leading-relaxed")}
                    rows={16}
                    placeholder={
                      "Paste here, either:\n• Claude format — Scene 1 / Narration: … / Visual prompt: …\n• Or a plain script — full narration text, we split it into scenes."
                    }
                    value={mScript}
                    onChange={(e) => setMScript(e.target.value)}
                  />
                </div>
                {preview.wordCount > 0 ? (
                  <div className="flex flex-wrap items-center gap-1.5 text-xs font-semibold text-gray-600">
                    <span>
                      ≈ {preview.scenes} scene{preview.scenes === 1 ? "" : "s"} · {preview.wordCount} words · ≈{" "}
                      {preview.duration} / {Number(mMinutes) || 10}:00
                    </span>
                    {preview.wordCount < manualTargetWords * 0.85 ? (
                      <span className="text-amber-600">short — aim ≈{manualTargetWords} words</span>
                    ) : preview.wordCount > manualTargetWords * 1.15 ? (
                      <span className="text-amber-600">long — aim ≈{manualTargetWords} words</span>
                    ) : (
                      <span className="text-green-600">✓ on target</span>
                    )}
                    <span
                      className={`rounded-full px-2 py-0.5 ${
                        preview.isSceneFormat ? "bg-green-100 text-green-800" : "bg-gray-100 text-gray-600"
                      }`}
                    >
                      {preview.isSceneFormat ? "Scene format — used as-is" : "Plain script — auto-split"}
                    </span>
                  </div>
                ) : (
                  <p className="text-xs text-gray-400">Tip: a 10-minute video is about 1,200–1,400 words.</p>
                )}
                <p className="text-[11px] text-gray-400">
                  ℹ️ Channel intro/subscribe notes are added automatically as the first, middle and last
                  scenes — don&apos;t paste them yourself.
                </p>
              </div>

              {/* Right: settings + help */}
              <div className="space-y-3 lg:col-span-2">
                <div className={`${card} grid grid-cols-2 gap-2`}>
                  <div>
                    <label className={lbl} title={`Goes into the copied Claude prompt (≈${manualTargetWords} words) and your script is compared against it.`}>
                      Target (min)
                    </label>
                    <input
                      type="number"
                      min={1}
                      max={30}
                      step={1}
                      value={mMinutes}
                      onChange={(e) => setMMinutes(Number(e.target.value))}
                      className={field}
                    />
                  </div>
                  <div>
                    <label className={lbl} title="Only used for plain scripts">
                      Words / scene
                    </label>
                    <select
                      className={field}
                      value={wordsPerScene}
                      onChange={(e) => setWordsPerScene(Number(e.target.value))}
                      disabled={preview.isSceneFormat}
                    >
                      <option value={25}>25 (≈12s)</option>
                      <option value={30}>30 (≈15s)</option>
                      <option value={40}>40 (≈20s) ★</option>
                      <option value={50}>50 (≈25s)</option>
                      <option value={60}>60 (≈30s)</option>
                    </select>
                  </div>
                </div>

                <div className="rounded-xl border border-indigo-100 bg-indigo-50/70 p-3 text-xs text-indigo-900">
                  <p className="text-sm font-bold">💡 Get a script free (no API)</p>
                  <ol className="mt-1 list-decimal space-y-0.5 pl-4 text-indigo-800">
                    <li>Copy our prompt and paste it in the <b>Claude app</b> with your topic.</li>
                    <li>Paste Claude&apos;s reply into the script box.</li>
                  </ol>
                  <p className="mt-1 text-indigo-700/80">Plain text from anywhere also works — it&apos;s auto-split.</p>
                  <button
                    type="button"
                    onClick={copyClaudePrompt}
                    className="mt-2 rounded-lg bg-gradient-to-r from-indigo-500 to-violet-500 px-3 py-1.5 text-sm font-bold text-white shadow-sm transition hover:opacity-90"
                  >
                    {copied ? "Copied ✓ — paste in Claude" : "📋 Copy prompt"}
                  </button>
                </div>

                <details className={card}>
                  <summary className="cursor-pointer text-sm font-bold text-slate-700">
                    Description &amp; tags <span className="font-normal text-gray-400">(optional)</span>
                  </summary>
                  <div className="mt-2 space-y-2">
                    <textarea
                      className={field.replace("text-sm", "text-[15px] leading-relaxed")}
                      rows={4}
                      placeholder="Description (with hashtags)…"
                      value={mDescription}
                      onChange={(e) => setMDescription(e.target.value)}
                    />
                    <Input
                      placeholder="Tags — documentary, history, explainer"
                      value={mTags}
                      onChange={(e) => setMTags(e.target.value)}
                    />
                  </div>
                </details>
              </div>
            </div>
          )}

          {/* Submit bar */}
          <div className="flex flex-wrap items-center justify-end gap-3">
            {error && <p className="mr-auto text-sm font-semibold text-red-600">{error}</p>}
            {settingsMsg && <span className="text-xs font-semibold text-emerald-700">{settingsMsg}</span>}
            <button
              type="button"
              onClick={saveSettings}
              disabled={!channelId}
              className="rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm font-bold text-slate-700 hover:border-indigo-300 hover:text-indigo-700 disabled:opacity-50"
              title="Remember the mode, language, number of facts, seconds per fact, board style, voice and speed for this channel"
            >
              💾 Save settings
            </button>
            <span className="text-xs text-gray-400">
              {mode === "manual" ? "Lands on the Scenes tab to generate voice + visuals." : "Opens the editor while the script is written."}
            </span>
            <button
              type="submit"
              disabled={saving}
              className="rounded-lg bg-gradient-to-r from-indigo-500 to-violet-500 px-4 py-2 text-sm font-bold text-white shadow-md shadow-indigo-500/25 transition hover:opacity-90 disabled:opacity-50"
            >
              {saving
                ? "Creating…"
                : mode === "lesson"
                  ? "📐 Create & write lesson"
                  : mode === "facts"
                  ? "💡 Create & write facts"
                  : mode === "auto"
                    ? "🤖 Create & write script"
                    : "✍️ Create with my script"}
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
