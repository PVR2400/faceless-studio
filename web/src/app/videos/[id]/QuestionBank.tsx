"use client";

import { useEffect, useState } from "react";
import { SaveButton } from "../../../components/ui";

export type LessonQBank = {
  ready: boolean;
  mcq?: number;
  short?: number;
  long?: number;
  verified?: number;
  issues?: { index: number; q: string; msg: string }[];
  created?: string | null;
  store_url: string | null;
};

type JobLite = { id: number; type: string; status: string; progress?: number | null; error?: string | null };

/** Lesson → paid question bank: generate (Claude + SymPy check), download the
 *  PDF to upload to your store, save the store link for YouTube descriptions. */
export function QuestionBankRow({
  api,
  videoId,
  qbank,
  jobs,
  english,
  reload,
  setError,
  setMsg,
}: {
  api: string;
  videoId: string;
  qbank: LessonQBank | null | undefined;
  jobs: JobLite[];
  english: boolean;
  reload: () => Promise<void>;
  setError: (m: string) => void;
  setMsg: (m: string) => void;
}) {
  const [link, setLink] = useState(qbank?.store_url || "");
  useEffect(() => setLink(qbank?.store_url || ""), [qbank?.store_url]);

  const job = jobs.find((j) => j.type === "qbank");
  const running = !!job && (job.status === "queued" || job.status === "running");
  const failed = job?.status === "failed" ? job.error : null;

  const generate = async () => {
    if (qbank?.ready && !confirm("Replace the current question bank with a new one?")) return;
    const res = await fetch(`${api}/videos/${videoId}/lesson/qbank`, { method: "POST" });
    if (!res.ok) {
      const b = await res.json().catch(() => ({}));
      setError(String(b.detail || `Question bank failed to start (${res.status})`));
      return;
    }
    setMsg("Writing the question bank with Claude — about 1–2 minutes. Solutions are maths-checked automatically.");
    await reload();
  };

  const saveLink = async () => {
    const res = await fetch(`${api}/videos/${videoId}/lesson/qbank-link`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url: link.trim() }),
    });
    if (!res.ok) {
      const b = await res.json().catch(() => ({}));
      setError(String(b.detail || `Link not saved (${res.status})`));
      return false;
    }
    await reload();
    return true;
  };

  const btn =
    "rounded-lg border px-2.5 py-1 text-xs font-bold transition disabled:opacity-60 border-gray-300 bg-white text-slate-600 hover:border-violet-300";

  return (
    <section className="space-y-2 px-3 py-2">
      <div className="flex flex-wrap items-center gap-2">
        <h4
          className="w-20 shrink-0 text-sm font-extrabold text-slate-800"
          title="A paid practice pack for this lesson: MCQs, short and long (board-exam) questions with a full answer key. Long-answer solutions are verified with SymPy. Sell the PDF on your store (Instamojo, Gumroad…) and link it from the video."
        >
          📝 Q-bank
        </h4>
        {!english ? (
          <span className="text-xs text-slate-500">Question banks are available for English lessons.</span>
        ) : (
          <>
            <button onClick={generate} disabled={running} className={btn}>
              {running
                ? `Writing… ${job?.progress ? `${job.progress}%` : ""}`
                : qbank?.ready
                  ? "↻ Regenerate"
                  : "📝 Generate question bank"}
            </button>
            {qbank?.ready && !running && (
              <>
                <span className="text-xs font-semibold text-slate-700">
                  {qbank.mcq} MCQ · {qbank.short} short · {qbank.long} long
                </span>
                {qbank.issues && qbank.issues.length > 0 ? (
                  <span className="rounded-md bg-rose-100 px-1.5 py-0.5 text-[11px] font-extrabold text-rose-700">
                    ⚠ {qbank.issues.length} solution(s) flagged — regenerate before selling
                  </span>
                ) : (
                  <span className="text-xs text-emerald-700">
                    ✓ {qbank.verified}/{qbank.long} worked solutions checked
                  </span>
                )}
                <a
                  href={`${api}/videos/${videoId}/lesson/qbank.pdf`}
                  download
                  className="rounded-lg border border-violet-500 bg-violet-50 px-2.5 py-1 text-xs font-bold text-violet-800 hover:bg-violet-100"
                >
                  ⬇ Download PDF
                </a>
              </>
            )}
            {failed && !running && <span className="text-xs font-semibold text-rose-600">Last try failed: {failed}</span>}
          </>
        )}
      </div>
      {english && qbank?.issues && qbank.issues.length > 0 && (
        <ul className="ml-[5.5rem] list-disc space-y-0.5 pl-4 text-xs text-rose-700">
          {qbank.issues.map((i) => (
            <li key={i.index}>
              Q{i.index + 1} ({i.q}): {i.msg}
            </li>
          ))}
        </ul>
      )}
      {english && qbank?.ready && (
        <div className="flex flex-wrap items-center gap-2 sm:ml-[5.5rem]">
          <input
            value={link}
            onChange={(e) => setLink(e.target.value)}
            placeholder="https://… store product link (Instamojo, Gumroad…)"
            className="min-w-[16rem] flex-1 rounded-lg border border-gray-300 bg-white px-2.5 py-1.5 text-sm text-slate-800 focus:border-violet-400 focus:outline-none"
          />
          <SaveButton
            onSave={saveLink}
            className="rounded-lg border border-violet-500 bg-violet-50 px-3 py-1.5 text-xs font-bold text-violet-800 hover:bg-violet-100"
          >
            Save link
          </SaveButton>
          <span className="w-full text-[11px] text-slate-500">
            Upload the PDF as a digital product in your store, set the price there, then paste the product link here —
            Publish adds “📝 Question bank with full answers…” under the free notes line.
          </span>
        </div>
      )}
    </section>
  );
}
