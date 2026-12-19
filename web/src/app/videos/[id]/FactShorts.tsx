"use client";

import { useCallback, useEffect, useState } from "react";
import { usePolling } from "../../../lib/usePolling";

type ShortItem = {
  fact: number;
  headline: string;
  title: string;
  description: string;
  status: "scripted" | "ready" | "failed";
  url: string | null;
  duration: number | null;
  error: string | null;
  words: number;
  lines: number;
  pub_id: number | null;
  pub_status: string | null;
  pub_error: string | null;
  yt_url: string | null;
  publish_at: string | null;
};
type ShortsData = { facts: number[]; shorts: ShortItem[]; full_video_url: string | null };
type JobLite = { id: number; type: string; status: string; progress?: number | null; error?: string | null };

const btn =
  "rounded-lg border px-3 py-1.5 text-sm font-bold transition disabled:opacity-50 border-gray-300 bg-white text-slate-700 hover:border-rose-300";

const tomorrow = () => {
  const d = new Date(Date.now() + 86400000);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};

const fileUrl = (api: string, u: string) => (u.startsWith("http") || u.startsWith("blob:") ? u : `${api}${u}`);

async function errText(res: Response, fallback: string) {
  const b = await res.json().catch(() => ({}));
  return String(b.detail || fallback);
}

/** Facts video → one 45–60 s vertical Short per fact (Claude rewrite + own
 *  narration + vertical render), then publish the picked ones one per day. */
export function FactShortsCard({
  api,
  videoId,
  jobs,
  ytConnected,
  reload,
  setError,
  setMsg,
}: {
  api: string;
  videoId: string;
  jobs: JobLite[];
  ytConnected: boolean;
  reload: () => Promise<void>;
  setError: (m: string) => void;
  setMsg: (m: string) => void;
}) {
  const [data, setData] = useState<ShortsData | null>(null);
  const [picked, setPicked] = useState<number[]>([]);
  const [startDay, setStartDay] = useState(tomorrow());
  const [time, setTime] = useState("18:00");
  const [busy, setBusy] = useState(false);
  const [titles, setTitles] = useState<Record<number, string>>({});

  const job = jobs.find((j) => j.type === "fshorts");
  const making = !!job && (job.status === "queued" || job.status === "running");

  const load = useCallback(async () => {
    const res = await fetch(`${api}/videos/${videoId}/fact-shorts`, { cache: "no-store" });
    if (res.ok) setData(await res.json());
  }, [api, videoId]);
  useEffect(() => {
    load();
  }, [load, job?.status]);
  const uploading = (data?.shorts || []).some((s) => s.pub_status === "queued" || s.pub_status === "uploading");
  usePolling(load, 6000, making || uploading);

  const make = async (body: { facts?: number[]; rewrite?: boolean }, note: string) => {
    setBusy(true);
    try {
      const res = await fetch(`${api}/videos/${videoId}/fact-shorts`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (!res.ok) throw new Error(await errText(res, `Shorts failed to start (${res.status})`));
      setMsg(note);
      await reload();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const saveTitle = async (s: ShortItem) => {
    const t = (titles[s.fact] ?? s.title).trim();
    if (t === s.title) return;
    const res = await fetch(`${api}/videos/${videoId}/fact-shorts/${s.fact}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title: t }),
    });
    if (!res.ok) setError(await errText(res, `Title not saved (${res.status})`));
    await load();
  };

  const publish = async (fact: number, publishAt: string | null) => {
    const res = await fetch(`${api}/publish/video/${videoId}/short/${fact}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(publishAt ? { publish_at: publishAt } : { privacy: "public" }),
    });
    if (!res.ok) throw new Error(`Fact #${fact}: ${await errText(res, `upload failed to start (${res.status})`)}`);
  };

  const schedulePicked = async () => {
    const order = (data?.shorts || []).map((s) => s.fact).filter((n) => picked.includes(n));
    if (!order.length) return;
    const [hh, mm] = time.split(":").map(Number);
    const [y, mo, d] = startDay.split("-").map(Number);
    setBusy(true);
    try {
      for (let i = 0; i < order.length; i++) {
        const when = new Date(y, mo - 1, d + i, hh || 0, mm || 0);
        if (when.getTime() < Date.now() + 15 * 60000) throw new Error("Pick a start time at least 15 minutes from now");
        await publish(order[i], when.toISOString());
      }
      setMsg(`${order.length} Short(s) uploading — each goes public on its day at ${time}.`);
      setPicked([]);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
      await load();
    }
  };

  const shorts = data?.shorts || [];
  const ready = shorts.filter((s) => s.status === "ready");
  const nFacts = data?.facts.length || 0;
  const canPick = (s: ShortItem) => s.status === "ready" && s.pub_status !== "done" && s.pub_status !== "queued" && s.pub_status !== "uploading";

  return (
    <div className="rounded-xl border border-rose-100 bg-rose-50/40 p-3">
      <h3 className="flex flex-wrap items-center gap-3 font-bold">
        <span>📱 Fact Shorts · 45–60 s each</span>
        <button
          onClick={() =>
            make(
              {},
              shorts.length
                ? "Making the missing Shorts…"
                : "Writing and making a Short for every fact — about 1 minute per Short.",
            )
          }
          disabled={busy || making || !nFacts}
          className="rounded-lg bg-rose-600 px-4 py-1.5 text-sm font-bold text-white shadow-sm hover:bg-rose-700 disabled:opacity-50"
          title="Claude rewrites each fact as a stand-alone Short (hook in the first 2 seconds, ends by pointing to the full video), then each gets its own narration and a vertical render with the fact's pictures."
        >
          {making
            ? `Making… ${job?.progress ? `${job.progress}%` : ""}`
            : shorts.length
              ? "▶ Make missing Shorts"
              : `✍️ Make ${nFacts || ""} Shorts`}
        </button>
        {shorts.length > 0 && !making && (
          <button
            onClick={() => {
              if (confirm("Write ALL Short scripts again and re-make every Short? Published Shorts stay on YouTube."))
                make({ rewrite: true }, "Rewriting every Short…");
            }}
            disabled={busy}
            className={btn}
          >
            ↻ Rewrite all
          </button>
        )}
        <span className="text-xs font-normal text-slate-500">
          ≈ ₹1–2 voice per Short + a few rupees of Claude · reuses the fact pictures (no new image cost)
        </span>
      </h3>
      {job?.status === "failed" && !making && (
        <p className="mt-1 text-sm font-semibold text-rose-600">Last try failed: {job.error}</p>
      )}
      <p className="mt-1 text-sm text-slate-600">
        Make one Short per fact, then <b>post the best 2–3 per video, one a day</b> — posting all of them on one day
        floods your subscribers and the Shorts compete with each other. Keep the rest for days with no new video.
      </p>
      {!data?.full_video_url && ready.length > 0 && (
        <p className="mt-1 rounded-md bg-amber-100 px-2 py-1 text-sm font-semibold text-amber-800">
          Publish the full video first — every Short&apos;s description starts with a link to it.
        </p>
      )}

      {shorts.length > 0 && (
        <div className="mt-3 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {shorts.map((s) => {
            const good = s.duration != null && s.duration >= 40 && s.duration <= 65;
            return (
              <div key={s.fact} className="space-y-2 rounded-lg border border-gray-100 bg-white p-2 shadow-sm">
                <div className="flex items-center justify-between gap-2">
                  <label className="flex items-center gap-2 text-sm font-extrabold text-slate-800">
                    <input
                      type="checkbox"
                      disabled={!canPick(s)}
                      checked={picked.includes(s.fact)}
                      onChange={(e) =>
                        setPicked((p) => (e.target.checked ? [...p, s.fact] : p.filter((n) => n !== s.fact)))
                      }
                    />
                    #{s.fact} · {s.headline}
                  </label>
                  {s.duration != null && (
                    <span
                      className={`rounded-md px-1.5 py-0.5 text-xs font-extrabold ${
                        good ? "bg-emerald-100 text-emerald-800" : "bg-amber-100 text-amber-800"
                      }`}
                    >
                      {Math.round(s.duration)} s
                    </span>
                  )}
                </div>
                {s.url && s.status === "ready" ? (
                  <video src={fileUrl(api, s.url)} controls preload="metadata" className="mx-auto aspect-[9/16] max-h-80 rounded-md bg-black" />
                ) : (
                  <div className="flex aspect-[9/16] max-h-80 items-center justify-center rounded-md bg-slate-100 text-center text-xs text-slate-500">
                    {s.status === "failed" ? `Failed: ${s.error || "see Jobs"}` : making ? "Making…" : "Script ready — not made yet"}
                  </div>
                )}
                <input
                  value={titles[s.fact] ?? s.title}
                  onChange={(e) => setTitles((t) => ({ ...t, [s.fact]: e.target.value }))}
                  onBlur={() => saveTitle(s)}
                  className="w-full rounded-md border border-gray-200 px-2 py-1 text-sm text-slate-800 focus:border-rose-300 focus:outline-none"
                  title="YouTube title (saved when you click outside)"
                />
                <div className="flex flex-wrap items-center gap-1.5">
                  {s.pub_status === "done" && s.yt_url ? (
                    <a href={s.yt_url} target="_blank" rel="noreferrer" className="text-sm font-bold text-emerald-700 underline">
                      ✓ {s.publish_at && new Date(s.publish_at) > new Date()
                        ? `Scheduled ${new Date(s.publish_at).toLocaleString([], { dateStyle: "medium", timeStyle: "short" })}`
                        : "On YouTube"}
                    </a>
                  ) : s.pub_status === "queued" || s.pub_status === "uploading" ? (
                    <span className="text-sm font-bold text-sky-700">Uploading…</span>
                  ) : (
                    <>
                      {s.pub_status === "failed" && (
                        <span className="w-full text-xs text-rose-600">Upload failed: {s.pub_error}</span>
                      )}
                      {ytConnected && s.status === "ready" && (
                        <button
                          onClick={async () => {
                            if (!confirm(`Publish the Short for fact #${s.fact} as PUBLIC now?`)) return;
                            try {
                              await publish(s.fact, null);
                              setMsg(`Short for fact #${s.fact} uploading (public).`);
                            } catch (e) {
                              setError(e instanceof Error ? e.message : String(e));
                            }
                            await load();
                          }}
                          className="rounded-md bg-red-600 px-2 py-1 text-xs font-bold text-white hover:bg-red-700"
                        >
                          ▶ Publish now
                        </button>
                      )}
                      <button
                        onClick={() => make({ facts: [s.fact] }, `Re-making the Short for fact #${s.fact} (same script, new voice)…`)}
                        disabled={busy || making}
                        className="rounded-md border border-gray-300 px-2 py-1 text-xs font-bold text-slate-600 hover:border-rose-300 disabled:opacity-50"
                        title="Same script, new voice and render"
                      >
                        ↻ Re-make
                      </button>
                      <button
                        onClick={() => make({ facts: [s.fact], rewrite: true }, `Rewriting the Short for fact #${s.fact}…`)}
                        disabled={busy || making}
                        className="rounded-md border border-gray-300 px-2 py-1 text-xs font-bold text-slate-600 hover:border-rose-300 disabled:opacity-50"
                        title="Claude writes a new script, then voice and render"
                      >
                        ✍️ Rewrite
                      </button>
                    </>
                  )}
                  {s.url && (
                    <a href={fileUrl(api, s.url)} download className="text-xs font-bold text-slate-500 underline">
                      ⬇ MP4
                    </a>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {ready.length > 0 && (
        <div className="mt-3 flex flex-wrap items-center gap-2 rounded-lg border border-gray-100 bg-white p-2">
          <span className="text-sm font-bold text-slate-700">📅 Schedule the {picked.length || "picked"} Short(s): one a day from</span>
          <input
            type="date"
            value={startDay}
            onChange={(e) => setStartDay(e.target.value)}
            className="rounded-md border border-gray-300 px-2 py-1 text-sm"
          />
          <span className="text-sm text-slate-600">at</span>
          <input
            type="time"
            value={time}
            onChange={(e) => setTime(e.target.value)}
            className="rounded-md border border-gray-300 px-2 py-1 text-sm"
          />
          <button
            onClick={schedulePicked}
            disabled={busy || !picked.length || !ytConnected}
            className="rounded-lg bg-rose-600 px-3 py-1.5 text-sm font-bold text-white hover:bg-rose-700 disabled:opacity-50"
          >
            {busy ? "Starting…" : `Upload & schedule ${picked.length || ""}`}
          </button>
          {!ytConnected && <span className="text-xs text-rose-600">Connect YouTube for this channel first.</span>}
          <span className="w-full text-xs text-slate-500">
            Tick the Shorts above (best facts first). They upload now as private and YouTube makes each public on its day.
            After upload, in YouTube Studio → Content → Shorts → open the Short → <b>Related video</b>, pick the full
            video — YouTube doesn&apos;t let apps set that link, so it takes one click per Short.
          </span>
        </div>
      )}
    </div>
  );
}
