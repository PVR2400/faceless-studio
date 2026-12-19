"use client";

// Facts video fields on New Video: language, topic (+ trending ideas), number
// of facts, duration and which of the creator's recorded clips will be used.
// Board style and narrator voice come from the shared lesson card.

import Link from "next/link";
import type { HostClip } from "../../channels/HostClips";

const lbl = "mb-1 block text-[11px] font-bold uppercase tracking-wide text-slate-500";
const field =
  "w-full rounded-lg border border-gray-300 bg-white px-2.5 py-1.5 text-sm focus:border-indigo-400 focus:outline-none focus:ring-2 focus:ring-indigo-100";
const chip = (active: boolean) =>
  `rounded-full border px-2.5 py-1 text-xs font-semibold ${
    active ? "border-indigo-500 bg-indigo-50 text-indigo-700" : "border-gray-300 bg-white hover:border-indigo-300"
  }`;

/** Student-friendly topics that do well as countdown facts videos (🔥 = most searched). */
export const FACT_IDEAS: { label: string; text: string; hot?: boolean }[] = [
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

/** ~105 s per fact (90-120 s stories) + hook/recap + your clips. 7 facts -> 14 min. */
export function factsMinutes(n: number): number {
  return Math.max(6, Math.round((n * 105 + 75) / 60));
}

const LANGS = [
  ["te-IN", "తెలుగు Telugu-English", "Telugu sentences with everyday English words — like top Telugu facts channels"],
  ["en-IN", "🇬🇧 English", "Simple spoken English for Indian viewers"],
] as const;

export default function FactsFields(props: {
  topic: string;
  setTopic: (t: string) => void;
  lang: "te-IN" | "en-IN";
  setLang: (l: "te-IN" | "en-IN") => void;
  count: number;
  setCount: (n: number) => void;
  minutes: number;
  setMinutes: (m: number) => void;
  words: number;
  clips: HostClip[];
  channelId: string;
}) {
  const { topic, setTopic, lang, setLang, count, setCount, minutes, setMinutes, words, clips, channelId } = props;
  const perFact = Math.round(((Number(minutes) || 14) * 60 * 0.9) / Math.max(1, count));
  const mine = clips.filter((c) => c.lang === (lang === "en-IN" ? "en" : "te"));
  const has = (s: HostClip["slot"]) => mine.filter((c) => c.slot === s).length;
  return (
    <>
      <p className="text-xs text-gray-500">
        Claude writes a countdown of facts (#{count} → #1, the most shocking last). Each fact is a 90–120 s story —
        hook, setup, reveal, why, twist — told in your voice over pictures and animations. Your recorded clips play at
        the start, between facts and at the end. Each fact becomes a YouTube chapter.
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
        <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
          <span className="text-xs font-semibold text-slate-500">Ideas:</span>
          {FACT_IDEAS.map((i) => (
            <button
              key={i.label}
              type="button"
              onClick={() => setTopic(i.text)}
              className={chip(topic === i.text)}
              title={i.text}
            >
              {i.hot ? "🔥 " : ""}
              {i.label}
            </button>
          ))}
        </div>
      </div>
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
          <label className={lbl}>Duration</label>
          <div className="flex items-center gap-1.5">
            <input
              type="number"
              min={6}
              max={25}
              step={1}
              value={minutes}
              onChange={(e) => setMinutes(Number(e.target.value))}
              className={`${field} w-20`}
            />
            <span className="text-sm text-gray-500">min · ≈ {perFact}s per fact · {words} words</span>
          </div>
        </div>
      </div>
      <p className={`text-sm ${perFact < 80 || perFact > 135 ? "text-amber-700" : "text-emerald-700"}`}>
        {perFact < 80
          ? "⚠ Under 80 s per fact is too short for a story — add minutes or use fewer facts."
          : perFact > 135
          ? "⚠ Over 2 min per fact drags — viewers skip. Use more facts or fewer minutes."
          : "✅ 90–120 s per fact: room for a full story, and 8+ min allows mid-roll ads."}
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
    </>
  );
}
