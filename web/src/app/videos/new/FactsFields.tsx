"use client";

// Facts video fields on New Video: language, topic (+ trending ideas), number
// of facts, duration and which of the creator's recorded clips will be used.
// Board style and narrator voice come from the shared lesson card.

import Link from "next/link";
import { useEffect, useState } from "react";
import type { HostClip } from "../../channels/HostClips";

const lbl = "mb-1 block text-[11px] font-bold uppercase tracking-wide text-slate-500";
const field =
  "w-full rounded-lg border border-gray-300 bg-white px-2.5 py-1.5 text-sm focus:border-indigo-400 focus:outline-none focus:ring-2 focus:ring-indigo-100";
const chip = (active: boolean) =>
  `rounded-full border px-2.5 py-1 text-xs font-semibold ${
    active ? "border-indigo-500 bg-indigo-50 text-indigo-700" : "border-gray-300 bg-white hover:border-indigo-300"
  }`;

type IdeaChip = { label: string; text: string; hot?: boolean };

/** English facts are for viewers in the USA and the UK: topics they search and watch most (🔥 = most searched). */
export const FACT_IDEAS_EN: IdeaChip[] = [
  { label: "Human body", text: "Human body facts that sound fake but are true", hot: true },
  { label: "US history", text: "American history facts they never taught you in school", hot: true },
  { label: "British history", text: "British history facts that sound made up", hot: true },
  { label: "Titanic", text: "Titanic facts most people don't know", hot: true },
  { label: "Space & NASA", text: "Space facts NASA confirmed that sound impossible", hot: true },
  { label: "Presidents", text: "The strangest facts about US presidents" },
  { label: "Royal family", text: "Royal family facts most people don't know" },
  { label: "Psychology", text: "Psychology facts about why people do what they do", hot: true },
  { label: "Strange laws", text: "Weird laws in the USA and the UK that still exist" },
  { label: "World War II", text: "World War II facts that sound unbelievable" },
  { label: "Fast food", text: "Fast food facts the big chains don't advertise" },
  { label: "Animal superpowers", text: "Animals with real-life superpowers" },
  { label: "Ocean", text: "Deep ocean facts and mysteries" },
  { label: "Inventions", text: "Famous inventions that happened by accident" },
  { label: "Money", text: "Money facts about the dollar and the pound you never knew" },
];

/** Telugu-English facts: topics that do well with Telugu viewers (🔥 = most searched). */
export const FACT_IDEAS: IdeaChip[] = [
  { label: "Human body", text: "Human body facts that sound fake but are true", hot: true },
  { label: "Space", text: "Space facts that will blow your mind", hot: true },
  { label: "Animal superpowers", text: "Animals with real-life superpowers", hot: true },
  { label: "Myths busted", text: "Science myths you probably still believe — busted", hot: true },
  { label: "India", text: "Amazing facts about India most people don't know" },
  { label: "Everyday science", text: "The science behind everyday things at home" },
  { label: "Brain & memory", text: "Brain and memory facts every student should know before exams" },
  { label: "Ocean", text: "Deep ocean facts and mysteries" },
  { label: "Inventions", text: "Famous inventions that happened by accident" },
  { label: "Earth & weather", text: "Earth and weather facts that seem impossible" },
  { label: "Food science", text: "Food science facts that will change how you eat" },
  { label: "Tech & internet", text: "Technology and internet facts you never knew" },
  { label: "Countries", text: "Strange rules and facts about countries around the world", hot: true },
  { label: "Ancient India", text: "Real discoveries of ancient India in maths, medicine and astronomy" },
];

export const FACT_SECONDS = [60, 75, 90, 105, 120, 150, 180];
export const DEFAULT_FACT_SECONDS = 105;

/** Narration minutes: N facts × seconds + ~1 min hook and recap (the creator's clips come on top). */
export function factsVoiceMinutes(n: number, seconds: number): number {
  return (n * seconds + 60) / 60;
}

const LANGS = [
  ["te-IN", "తెలుగు Telugu-English", "Telugu sentences with everyday English words — like top Telugu facts channels"],
  ["en-IN", "🇺🇸🇬🇧 English · US & UK", "For viewers in the USA and the UK: their topics, references, money and units"],
] as const;

const RECENT_IDEA = "This month's most amazing news in science, space, technology and world records";

type Series = { series: string; lang: "te" | "en"; topic: string; videos: number; facts: number; next_part: number };
type LibVideo = { id: number; series: string; lang: "te" | "en"; part: number | null; title: string; facts: string[] };
type Idea = { label: string; topic: string; why: string };

const seriesKey = (t: string) =>
  t
    .toLowerCase()
    .replace(/[^\p{L}\p{N}\p{M}\s]/gu, " ")
    .replace(/\s+/g, " ")
    .trim();

export default function FactsFields(props: {
  topic: string;
  setTopic: (t: string) => void;
  lang: "te-IN" | "en-IN";
  setLang: (l: "te-IN" | "en-IN") => void;
  count: number;
  setCount: (n: number) => void;
  seconds: number;
  setSeconds: (s: number) => void;
  recent: boolean;
  setRecent: (r: boolean) => void;
  quiz: boolean;
  setQuiz: (q: boolean) => void;
  words: number;
  clipSeconds: number;
  clips: HostClip[];
  channelId: string;
}) {
  const { topic, setTopic, lang, setLang, count, setCount, seconds, setSeconds, recent, setRecent } = props;
  const { quiz, setQuiz } = props;
  const { words, clipSeconds, clips, channelId } = props;
  const short = lang === "en-IN" ? "en" : "te";
  const [series, setSeries] = useState<Series[]>([]);
  const [videos, setVideos] = useState<LibVideo[]>([]);
  const [ideas, setIdeas] = useState<Idea[]>([]);
  const [ideasBusy, setIdeasBusy] = useState(false);
  const [ideasErr, setIdeasErr] = useState<string | null>(null);
  const [openLib, setOpenLib] = useState(false);

  useEffect(() => {
    if (!channelId) return;
    let live = true;
    fetch(`/backend/channels/${channelId}/facts-library`)
      .then((r) => (r.ok ? r.json() : { series: [], videos: [] }))
      .then((d) => {
        if (!live) return;
        setSeries(d.series || []);
        setVideos(d.videos || []);
      })
      .catch(() => {});
    return () => {
      live = false;
    };
  }, [channelId]);

  const mySeries = series.filter((g) => g.lang === short);
  const made = (text: string) => mySeries.find((g) => g.series === seriesKey(text));
  const current = topic.trim() ? made(topic) : undefined;
  const totalFacts = mySeries.reduce((a, g) => a + g.facts, 0);

  const freshIdeas = async () => {
    setIdeasBusy(true);
    setIdeasErr(null);
    try {
      const r = await fetch(`/backend/channels/${channelId}/facts-ideas`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ language: lang }),
      });
      if (!r.ok) throw new Error((await r.json().catch(() => ({})))?.detail || `Failed (${r.status})`);
      setIdeas((await r.json()).ideas || []);
    } catch (e) {
      setIdeasErr(e instanceof Error ? e.message : "Could not get ideas");
    } finally {
      setIdeasBusy(false);
    }
  };

  const ideaChip = (label: string, text: string, hot?: boolean, title?: string) => {
    const g = made(text);
    return (
      <button
        key={`${label}-${text}`}
        type="button"
        onClick={() => setTopic(text)}
        className={chip(topic === text)}
        title={(title ? `${title}\n` : "") + text + (g ? `\nMade: ${g.videos} video(s), ${g.facts} facts — next is Part ${g.next_part}` : "")}
      >
        {hot ? "🔥 " : ""}
        {label}
        {g ? <span className="ml-1 rounded-full bg-emerald-100 px-1.5 text-[10px] text-emerald-700">×{g.videos}</span> : null}
      </button>
    );
  };

  const mine = clips.filter((c) => c.lang === short);
  const has = (s: HostClip["slot"]) => mine.filter((c) => c.slot === s).length;
  const totalMin = factsVoiceMinutes(count, seconds) + clipSeconds / 60;

  return (
    <>
      <p className="text-xs text-gray-500">
        Claude writes a countdown of facts (#{count} → #1, the most shocking last). Each fact is a story — hook, setup,
        reveal, why, twist — told in your voice over pictures and animations. Your recorded clips play at the start,
        between facts and at the end. Each fact becomes a YouTube chapter; facts used in earlier videos are never
        repeated.
      </p>
      <div>
        <label className={lbl}>Language</label>
        <div className="flex gap-1 rounded-xl bg-slate-100 p-1">
          {LANGS.map(([lv, label, title]) => (
            <button
              key={lv}
              type="button"
              title={title}
              onClick={() => setLang(lv)}
              className={`flex-1 rounded-lg px-3 py-1.5 text-sm font-bold transition ${
                lang === lv ? "bg-white text-indigo-700 shadow-sm" : "text-slate-500 hover:text-slate-800"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
        {lang === "en-IN" && (
          <p className="mt-1 text-xs text-amber-700">
            Topics, examples, money and units are written for US &amp; UK viewers. Note: the narrator voices are
            Indian-English (Sarvam) — for US/UK viewers a US or UK accent will keep more of them watching; that comes with
            the Azure voices.
          </p>
        )}
      </div>
      <div>
        <label className={lbl}>Facts topic</label>
        <textarea
          className={field.replace("text-sm", "text-[17px] leading-relaxed")}
          rows={2}
          placeholder="e.g. Human body facts that sound fake but are true"
          value={topic}
          onChange={(e) => setTopic(e.target.value)}
          required
        />
        <p className="mt-1 text-xs font-semibold text-slate-600">
          {!topic.trim()
            ? ""
            : current
            ? `📚 Part ${current.next_part} of this series — ${current.videos} video(s) and ${current.facts} facts already made; Claude picks new facts only.`
            : "🆕 New series — this will be Part 1."}
        </p>
        <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
          <span className="text-xs font-semibold text-slate-500">Ideas:</span>
          {(lang === "en-IN" ? FACT_IDEAS_EN : FACT_IDEAS).map((i) => ideaChip(i.label, i.text, i.hot))}
          <button
            type="button"
            onClick={() => {
              setTopic(RECENT_IDEA);
              setRecent(true);
            }}
            className={chip(topic === RECENT_IDEA)}
            title="Real events from the last few weeks, researched on the web with sources"
          >
            📰 This month&apos;s news
          </button>
          <button
            type="button"
            onClick={freshIdeas}
            disabled={ideasBusy || !channelId}
            className="rounded-full border border-violet-300 bg-violet-50 px-2.5 py-1 text-xs font-bold text-violet-700 hover:bg-violet-100 disabled:opacity-50"
            title="Claude suggests new topics this channel hasn't made yet (a few paise)"
          >
            {ideasBusy ? "Thinking…" : "✨ Fresh ideas"}
          </button>
        </div>
        {ideas.length > 0 && (
          <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
            <span className="text-xs font-semibold text-violet-600">New for you:</span>
            {ideas.map((i) => ideaChip(i.label, i.topic, false, i.why))}
          </div>
        )}
        {ideasErr && <p className="mt-1 text-xs text-red-600">{ideasErr}</p>}
      </div>
      <label className="flex cursor-pointer items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-2 text-sm">
        <input type="checkbox" className="mt-0.5" checked={recent} onChange={(e) => setRecent(e.target.checked)} />
        <span>
          <b>📰 Recent real events</b> — Claude searches the web for things that happened in the last few weeks
          (discoveries, space, tech, records) and lists the sources in the description. Crime, accidents, politics and
          rumours are skipped. Adds about ₹5–10 per video for the searches.
        </span>
      </label>
      <label className="flex cursor-pointer items-start gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-2 text-sm">
        <input type="checkbox" className="mt-0.5" checked={quiz} onChange={(e) => setQuiz(e.target.checked)} />
        <span>
          <b>🧠 Quiz moments</b> — on 2–3 facts the narrator asks “Guess first: A, B or C?”, a quiz card with a 3-2-1
          countdown appears, then the answer lights up green. Viewers who guess stay to see if they were right, and many
          comment their answer — both help the video get recommended. Free.
        </span>
      </label>
      <div className="grid gap-3 sm:grid-cols-2">
        <div>
          <label className={lbl}>Number of facts</label>
          <div className="flex flex-wrap gap-1.5">
            {[5, 6, 7, 8, 10].map((n) => (
              <button key={n} type="button" onClick={() => setCount(n)} className={chip(count === n)}>
                {n}
                {n === 7 ? " ★" : ""}
              </button>
            ))}
          </div>
        </div>
        <div>
          <label className={lbl}>Each fact</label>
          <div className="flex flex-wrap gap-1.5">
            {FACT_SECONDS.map((sec) => (
              <button
                key={sec}
                type="button"
                onClick={() => setSeconds(sec)}
                className={chip(seconds === sec)}
                title={sec === DEFAULT_FACT_SECONDS ? "Standard — a full story without dragging" : undefined}
              >
                {sec < 120 ? `${sec}s` : `${sec / 60} min`}
                {sec === DEFAULT_FACT_SECONDS ? " ★" : ""}
              </button>
            ))}
          </div>
        </div>
      </div>
      <p className={`text-sm ${seconds < 90 || seconds > 150 ? "text-amber-700" : "text-emerald-700"}`}>
        ⏱ Video ≈ <b>{Math.round(totalMin)} min</b> ({count} × {seconds}s + hook/recap
        {clipSeconds ? ` + your clips ${Math.round(clipSeconds)}s` : ""}) · {words} words.{" "}
        {seconds < 90
          ? "⚠ Short facts feel like a list, not a story — fine for quick-fire videos."
          : seconds > 150
          ? "⚠ Over 2½ min per fact drags — only for really deep stories."
          : totalMin < 8
          ? "💡 Under 8 min means no mid-roll ads — add a fact or a few seconds."
          : "✅ Story length with 8+ min for mid-roll ads."}
      </p>
      <div className="rounded-lg bg-slate-50 px-2.5 py-2 text-sm">
        <span className="font-semibold text-slate-700">🎥 Your clips ({lang === "en-IN" ? "English" : "Telugu"}): </span>
        <span className={has("intro") ? "text-emerald-700" : "text-gray-400"}>Intro {has("intro") ? "✓" : "—"}</span>
        {" · "}
        <span className={has("engage") ? "text-emerald-700" : "text-gray-400"}>
          Engagement {has("engage") ? `×${has("engage")}` : "—"}
        </span>
        {" · "}
        <span className={has("outro") ? "text-emerald-700" : "text-gray-400"}>Outro {has("outro") ? "✓" : "—"}</span>
        {(!has("intro") || !has("outro")) && (
          <span className="text-gray-500">
            {" "}
            — missing ones use the voice instead.{" "}
            <Link href={`/channels/${channelId}`} className="font-semibold text-indigo-600 hover:underline">
              Add clips →
            </Link>
          </span>
        )}
      </div>
      <div className="rounded-lg border border-gray-100">
        <button
          type="button"
          onClick={() => setOpenLib((o) => !o)}
          className="flex w-full items-center justify-between px-2.5 py-2 text-left text-sm font-semibold text-slate-700"
        >
          <span>
            📚 Facts library ({lang === "en-IN" ? "English" : "Telugu"}): {mySeries.length} series · {totalFacts} facts made
          </span>
          <span className="text-xs text-indigo-600">{openLib ? "Hide" : "Show"}</span>
        </button>
        {openLib && (
          <div className="max-h-72 space-y-2 overflow-y-auto border-t border-gray-100 px-2.5 py-2 text-xs">
            {mySeries.length === 0 && <p className="text-gray-500">No facts videos yet in this language.</p>}
            {mySeries.map((g) => (
              <div key={g.series}>
                <div className="flex items-center justify-between gap-2">
                  <button
                    type="button"
                    onClick={() => setTopic(g.topic)}
                    className="text-left font-bold text-slate-800 hover:text-indigo-700"
                    title="Use this topic for the next Part"
                  >
                    {g.topic}
                  </button>
                  <span className="shrink-0 text-gray-500">
                    {g.videos} video(s) · {g.facts} facts · next Part {g.next_part}
                  </span>
                </div>
                <ul className="ml-3 mt-0.5 list-disc text-gray-500">
                  {videos
                    .filter((v) => v.series === g.series && v.lang === short)
                    .map((v) => (
                      <li key={v.id}>
                        <Link href={`/videos/${v.id}`} className="text-indigo-600 hover:underline">
                          {v.part ? `Part ${v.part}` : v.title || `Video ${v.id}`}
                        </Link>
                        {v.facts.length ? `: ${v.facts.join(" · ")}` : " (script not written yet)"}
                      </li>
                    ))}
                </ul>
              </div>
            ))}
          </div>
        )}
      </div>
    </>
  );
}
