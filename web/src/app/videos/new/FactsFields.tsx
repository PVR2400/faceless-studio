"use client";

// Facts video fields on New Video: topic (+ trending ideas), number of facts
// and duration. Board style, teacher and voice come from the shared lesson card.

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
];

/** ~65 s per fact + intro/recap. 10 facts -> 11 min. */
export function factsMinutes(n: number): number {
  return Math.max(5, Math.round((n * 65) / 60 + 0.6));
}

export default function FactsFields(props: {
  topic: string;
  setTopic: (t: string) => void;
  count: number;
  setCount: (n: number) => void;
  minutes: number;
  setMinutes: (m: number) => void;
  words: number;
}) {
  const { topic, setTopic, count, setCount, minutes, setMinutes, words } = props;
  const perFact = Math.round(((Number(minutes) || 11) * 60 * 0.9) / Math.max(1, count));
  return (
    <>
      <p className="text-xs text-gray-500">
        Claude writes a countdown of amazing facts (#{count} → #1, the best one last). For each fact the teacher asks a
        hook question, reveals the fact, explains why with a picture or animation, and the student guesses, reacts and
        jokes. English, voice-synced board — each fact becomes a YouTube chapter.
      </p>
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
            {[8, 10, 12, 15].map((n) => (
              <button key={n} type="button" onClick={() => setCount(n)} className={chip(count === n)}>
                {n}
                {n === 10 ? " ★" : ""}
              </button>
            ))}
          </div>
        </div>
        <div>
          <label className={lbl}>Duration</label>
          <div className="flex items-center gap-1.5">
            <input
              type="number"
              min={5}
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
      <p className={`text-sm ${perFact < 45 ? "text-amber-700" : perFact > 100 ? "text-amber-700" : "text-emerald-700"}`}>
        {perFact < 45
          ? "⚠ Under 45 s per fact feels rushed — add minutes or use fewer facts."
          : perFact > 100
          ? "⚠ Over 100 s per fact drags — viewers skip. Use more facts or fewer minutes."
          : count === 15
          ? "💡 15 facts is a long deep-dive — great for evergreen topics like the human body; keep it occasional."
          : "✅ Sweet spot: 10 facts ≈ 11 min — strong retention, and 8+ min allows mid-roll ads."}
      </p>
    </>
  );
}
