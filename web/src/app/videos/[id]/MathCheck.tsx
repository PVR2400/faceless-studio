"use client";

import { useState } from "react";
import { SaveButton } from "../../../components/ui";

export type LessonIssue = {
  slide: number;
  item: number;
  slide_title: string;
  show: string;
  note: string;
  say: string;
  msg: string;
};

export type LessonCheck = {
  summary: { ok: number; error: number; unchecked: number };
  math_items: number;
  checked: boolean;
  issues: LessonIssue[];
};

const field =
  "w-full rounded-lg border border-gray-300 bg-white px-2.5 py-1.5 font-mono text-base text-slate-800 focus:border-emerald-400 focus:outline-none";

function IssueRow({
  api,
  videoId,
  issue,
  onSaved,
  onError,
}: {
  api: string;
  videoId: string;
  issue: LessonIssue;
  onSaved: (cleared: number) => Promise<void>;
  onError: (msg: string) => void;
}) {
  const [show, setShow] = useState(issue.show.replace(/^\$|\$$/g, ""));
  const [note, setNote] = useState(issue.note);

  const save = async () => {
    const res = await fetch(`${api}/videos/${videoId}/lesson/item`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ slide: issue.slide, item: issue.item, show, note }),
    });
    if (!res.ok) {
      const body = await res.json().catch(() => ({}));
      onError(`Fix not saved: ${body.detail || res.status}`);
      return false;
    }
    const body = await res.json();
    await onSaved(body.cleared || 0);
    return true;
  };

  return (
    <li className="space-y-1.5 rounded-xl border border-rose-200 bg-rose-50/60 p-2.5">
      <div className="flex flex-wrap items-baseline gap-x-2 text-sm">
        <span className="font-extrabold text-rose-700">
          ✗ Slide {issue.slide + 1} · line {issue.item + 1}
        </span>
        <span className="truncate text-[15px] text-slate-600">{issue.slide_title}</span>
      </div>
      <p className="text-sm font-semibold text-rose-800">{issue.msg}</p>
      <div className="flex flex-wrap items-center gap-2">
        <input className={`${field} min-w-[16rem] flex-1`} value={show} onChange={(e) => setShow(e.target.value)} title="Board line (LaTeX, no $)" />
        <input
          className={`${field} w-56 font-sans text-[15px]`}
          value={note}
          onChange={(e) => setNote(e.target.value)}
          placeholder="side note (optional)"
        />
        <SaveButton
          onSave={save}
          className="rounded-lg border border-emerald-500 bg-emerald-50 px-3 py-1.5 text-sm font-bold text-emerald-800 hover:bg-emerald-100"
        >
          Save fix & re-check
        </SaveButton>
      </div>
      {issue.say && (
        <p className="text-[15px] leading-relaxed text-slate-600" title="What the voice says for this line">
          🎙️ {issue.say}
        </p>
      )}
    </li>
  );
}

/** Lesson maths review: SymPy check summary + editable flagged steps. */
export function MathCheckPanel({
  api,
  videoId,
  check,
  reload,
  setError,
  setMsg,
}: {
  api: string;
  videoId: string;
  check: LessonCheck | null | undefined;
  reload: () => Promise<void>;
  setError: (msg: string) => void;
  setMsg: (msg: string) => void;
}) {
  const [running, setRunning] = useState(false);
  if (!check || !check.math_items) return null;
  const { ok, error, unchecked } = check.summary;

  const run = async () => {
    setRunning(true);
    try {
      const res = await fetch(`${api}/videos/${videoId}/lesson/check`, { method: "POST" });
      if (!res.ok) {
        setError(`Maths check failed (${res.status})`);
        return;
      }
      await reload();
    } finally {
      setRunning(false);
    }
  };

  return (
    <section className="space-y-2 px-3 py-2">
      <div className="flex flex-wrap items-center gap-2">
        <h4
          className="w-20 shrink-0 text-base font-extrabold text-slate-800"
          title="Every maths line is verified with SymPy: arithmetic, algebra identities, and that each solving step keeps the right answers. Lines it can't decide (geometry, inequalities, first lines) are 'not checkable', never marked wrong."
        >
          🧮 Maths
        </h4>
        {check.checked ? (
          <span className="text-sm font-semibold text-slate-700">
            <span className="text-emerald-700">✓ {ok} verified</span>
            {" · "}
            <span className={error ? "font-extrabold text-rose-700" : "text-slate-500"}>
              {error ? `✗ ${error} wrong` : "0 wrong"}
            </span>
            {" · "}
            <span className="text-slate-500">{unchecked} not checkable</span>
          </span>
        ) : (
          <span className="text-sm text-slate-500">Not checked yet ({check.math_items} maths lines)</span>
        )}
        <button
          onClick={run}
          disabled={running}
          className="rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-sm font-bold text-slate-600 hover:border-emerald-300 disabled:opacity-60"
        >
          {running ? "Checking…" : check.checked ? "↻ Re-check" : "Run maths check"}
        </button>
      </div>
      {check.issues.length > 0 && (
        <ul className="space-y-2">
          {check.issues.map((it) => (
            <IssueRow
              key={`${it.slide}:${it.item}:${it.show}`}
              api={api}
              videoId={videoId}
              issue={it}
              onError={setError}
              onSaved={async (cleared) => {
                setMsg(
                  cleared
                    ? `Board line fixed — ${cleared} slide(s) cleared: click ② 📐 Generate slides to redraw. If the voice says the wrong number too, edit that scene's narration and re-voice it.`
                    : "Board line fixed. If the voice says the wrong number too, edit that scene's narration and re-voice it."
                );
                await reload();
              }}
            />
          ))}
        </ul>
      )}
    </section>
  );
}
