"use client";

import { useEffect, useRef, useState } from "react";

const API = "/backend"; // same-origin proxy: checks login, adds the API key

const absUrl = (u?: string | null) =>
  !u ? "" : u.startsWith("http") || u.startsWith("data:") || u.startsWith("blob:") ? u : `${API}${u}`;

const fmtDur = (sec: number) =>
  `${Math.floor(sec / 60)}:${String(Math.floor(sec % 60)).padStart(2, "0")}`;

const fmtSize = (bytes: number) =>
  bytes >= 1024 * 1024 ? `${(bytes / (1024 * 1024)).toFixed(1)} MB` : `${Math.round(bytes / 1024)} KB`;

type Part = {
  index: number;
  label: string;
  url: string;
  thumb_url?: string | null;
  duration: number;
  size: number;
};

type Manifest = {
  job_id: number;
  source: string;
  count: number;
  duration: number;
  zip_url?: string | null;
  parts: Part[];
};

type ShotJob = {
  job_id: number;
  status: string;
  progress?: number | null;
  error?: string | null;
  log?: string;
  manifest?: Manifest | null;
};

type VideoLite = { id: number; title?: string | null; topic: string };

export default function ShotsPage() {
  const [sourceTab, setSourceTab] = useState<"url" | "upload">("url");
  const [url, setUrl] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [count, setCount] = useState(10);
  const [starting, setStarting] = useState(false);
  const [job, setJob] = useState<ShotJob | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [videos, setVideos] = useState<VideoLite[]>([]);
  const [assignVideoId, setAssignVideoId] = useState("");
  const [assignMsg, setAssignMsg] = useState<string | null>(null);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    fetch(`${API}/videos`)
      .then((r) => (r.ok ? r.json() : []))
      .then(setVideos)
      .catch(() => setVideos([]));
  }, []);

  useEffect(() => {
    return () => {
      if (pollRef.current) clearInterval(pollRef.current);
    };
  }, []);

  const startPolling = (jobId: number) => {
    if (pollRef.current) clearInterval(pollRef.current);
    const tick = async () => {
      try {
        const res = await fetch(`${API}/shots/${jobId}`, { cache: "no-store" });
        if (!res.ok) return;
        const data: ShotJob = await res.json();
        setJob(data);
        if (["done", "failed", "cancelled"].includes(data.status) && pollRef.current) {
          clearInterval(pollRef.current);
          pollRef.current = null;
        }
      } catch {
        /* transient — next tick retries */
      }
    };
    tick();
    // Every 5 s; skip ticks while the tab is in the background.
    pollRef.current = setInterval(() => {
      if (!document.hidden) tick();
    }, 5000);
  };

  const errDetail = async (r: Response, fb: string) => {
    try {
      const b = await r.json();
      if (b?.detail) return String(b.detail);
    } catch {}
    return fb;
  };

  const start = async (ev: React.FormEvent) => {
    ev.preventDefault();
    setError(null);
    setAssignMsg(null);
    setJob(null);
    const n = Math.max(1, Math.min(100, Number(count) || 10));
    setCount(n);
    setStarting(true);
    try {
      let res: Response;
      if (sourceTab === "url") {
        if (!url.trim()) throw new Error("Paste a YouTube URL first.");
        res = await fetch(`${API}/shots/from-url`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ url: url.trim(), count: n }),
        });
      } else {
        if (!file) throw new Error("Choose a video file first.");
        const fd = new FormData();
        fd.append("file", file);
        fd.append("count", String(n));
        res = await fetch(`${API}/shots/from-upload`, { method: "POST", body: fd });
      }
      if (!res.ok) throw new Error(await errDetail(res, `Start failed (${res.status})`));
      const data = await res.json();
      startPolling(data.job_id);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Start failed");
    } finally {
      setStarting(false);
    }
  };

  const assign = async () => {
    if (!job?.manifest || !assignVideoId) return;
    setError(null);
    setAssignMsg(null);
    const res = await fetch(`${API}/shots/${job.job_id}/assign`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ video_id: Number(assignVideoId) }),
    });
    if (!res.ok) {
      setError(await errDetail(res, `Assign failed (${res.status})`));
      return;
    }
    const d = await res.json();
    setAssignMsg(
      `✓ Assigned ${d.assigned} part(s) in order` +
        (d.remaining_parts > 0 ? ` · ${d.remaining_parts} part(s) left over (no empty scenes left)` : "") +
        (d.scenes_still_without_visual > 0
          ? ` · ${d.scenes_still_without_visual} scene(s) still need visuals`
          : "")
    );
  };

  const busy = job && (job.status === "queued" || job.status === "running");
  const segBtn = (active: boolean) =>
    `rounded-lg px-3 py-1.5 text-sm font-bold transition ${
      active ? "bg-white text-indigo-700 shadow-sm" : "text-slate-500 hover:text-slate-800"
    }`;
  const nParts = Math.max(1, Math.min(100, Number(count) || 1));

  return (
    <div className="mx-auto w-full max-w-6xl p-4">
      <div className="mb-4">
        <h1 className="text-xl font-extrabold tracking-tight text-slate-900">✂️ Shot Splitter</h1>
        <p className="text-xs text-gray-500">
          Split a video into <b>Part-01, Part-02, …</b> in order — download the parts or assign them
          straight into a video&apos;s empty scenes.
        </p>
      </div>

      {/* One-line form */}
      <form onSubmit={start} className="rounded-xl border border-gray-100 bg-white p-3 shadow-sm">
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex gap-1 rounded-xl bg-slate-100 p-1">
            <button
              type="button"
              onClick={() => setSourceTab("url")}
              className={segBtn(sourceTab === "url")}
              title="Downloads up to 1080p in the worker"
            >
              🔗 URL
            </button>
            <button
              type="button"
              onClick={() => setSourceTab("upload")}
              className={segBtn(sourceTab === "upload")}
              title="MP4/MOV/MKV/WebM etc., up to ~500 MB"
            >
              ⬆️ Upload
            </button>
          </div>

          {sourceTab === "url" ? (
            <input
              placeholder="https://www.youtube.com/watch?v=…"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              title="If YouTube blocks the server download (bot check), download the video on your device and use Upload instead — same result."
              className="min-w-56 flex-1 rounded-lg border border-gray-300 px-2.5 py-1.5 text-sm focus:border-indigo-400 focus:outline-none focus:ring-2 focus:ring-indigo-100"
            />
          ) : (
            <div className="flex min-w-56 flex-1 items-center gap-2">
              <label className="cursor-pointer rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-sm font-semibold text-slate-700 hover:border-indigo-300 hover:bg-indigo-50">
                {file ? "Change file" : "Choose video file"}
                <input
                  type="file"
                  accept="video/*"
                  className="hidden"
                  onChange={(e) => {
                    setFile(e.target.files?.[0] || null);
                    e.target.value = "";
                  }}
                />
              </label>
              {file && (
                <span className="min-w-0 truncate text-sm text-gray-600" title={file.name}>
                  {file.name} ({fmtSize(file.size)})
                </span>
              )}
            </div>
          )}

          <label
            className="flex items-center gap-1.5 text-sm text-slate-600"
            title={`Split evenly into exactly this many parts: Part-01 … Part-${String(nParts).padStart(2, "0")}`}
          >
            <span className="text-[11px] font-bold uppercase tracking-wide text-slate-500">Shots</span>
            <input
              type="number"
              min={1}
              max={100}
              step={1}
              value={count}
              onChange={(e) => setCount(Number(e.target.value))}
              className="w-20 rounded-lg border border-gray-300 px-2 py-1.5 text-sm"
            />
          </label>

          <button
            type="submit"
            disabled={starting || !!busy}
            className="rounded-lg bg-gradient-to-r from-indigo-500 to-violet-500 px-4 py-2 text-sm font-bold text-white shadow-md shadow-indigo-500/25 transition hover:opacity-90 disabled:opacity-50"
          >
            {starting ? "Starting…" : busy ? "Splitting…" : "✂️ Split"}
          </button>
        </div>
        {error && <p className="mt-2 rounded-lg bg-red-50 px-3 py-1.5 text-sm text-red-600">{error}</p>}
      </form>

      {job && (
        <div className="mt-3 space-y-3 rounded-xl border border-gray-100 bg-white p-3 shadow-sm">
          {/* Status line */}
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span
              className={`rounded-full px-2 py-0.5 text-xs font-bold ${
                job.status === "done"
                  ? "bg-green-100 text-green-800"
                  : job.status === "failed"
                    ? "bg-red-100 text-red-700"
                    : "bg-amber-100 text-amber-800"
              }`}
            >
              Job #{job.job_id} · {job.status}
              {job.progress != null && busy ? ` · ${job.progress}%` : ""}
            </span>
            {job.progress != null && busy && (
              <span className="h-1.5 w-40 overflow-hidden rounded-full bg-gray-200">
                <span className="block h-full bg-indigo-500 transition-all" style={{ width: `${job.progress}%` }} />
              </span>
            )}
            {job.manifest && (
              <>
                <span className="font-semibold text-slate-700">
                  {job.manifest.count} shots · source {fmtDur(job.manifest.duration)}
                </span>
                {job.manifest.zip_url && (
                  <a
                    href={absUrl(job.manifest.zip_url)}
                    download
                    className="ml-auto rounded-lg border border-gray-300 bg-white px-3 py-1 text-xs font-bold text-slate-700 hover:border-indigo-300 hover:bg-indigo-50"
                  >
                    ⬇ All (.zip)
                  </a>
                )}
              </>
            )}
          </div>
          {job.error && <p className="text-sm text-red-600">{job.error}</p>}
          {job.log && (
            <details>
              <summary className="cursor-pointer text-xs font-semibold text-gray-500">Log</summary>
              <pre className="mt-1 max-h-40 overflow-auto rounded bg-gray-50 p-2 font-mono text-[11px] text-gray-600">
                {job.log}
              </pre>
            </details>
          )}

          {job.manifest && (
            <>
              {/* Assign */}
              <div className="flex flex-wrap items-center gap-2 rounded-lg border border-indigo-100 bg-indigo-50/70 px-3 py-2">
                <span className="text-xs font-bold uppercase tracking-wide text-indigo-700">Assign in order to</span>
                <select
                  className="min-w-48 flex-1 rounded-lg border border-gray-300 bg-white px-2 py-1 text-base"
                  value={assignVideoId}
                  onChange={(e) => setAssignVideoId(e.target.value)}
                >
                  <option value="">Choose a video…</option>
                  {videos.map((v) => (
                    <option key={v.id} value={v.id}>
                      #{v.id} {v.title || v.topic}
                    </option>
                  ))}
                </select>
                <button
                  onClick={assign}
                  disabled={!assignVideoId}
                  title="Fills the video's empty scenes with Part-01, Part-02, … in order"
                  className="rounded-lg bg-indigo-600 px-3 py-1 text-sm font-bold text-white hover:bg-indigo-700 disabled:opacity-50"
                >
                  Assign to empty scenes
                </button>
                {assignMsg && <span className="w-full text-xs font-semibold text-green-700">{assignMsg}</span>}
              </div>

              {/* Parts */}
              <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5">
                {job.manifest.parts.map((p) => (
                  <div key={p.index} className="overflow-hidden rounded-lg border bg-white shadow-sm">
                    <video
                      controls
                      preload="none"
                      poster={p.thumb_url ? absUrl(p.thumb_url) : undefined}
                      src={absUrl(p.url)}
                      className="aspect-video w-full bg-black object-cover"
                    />
                    <div className="flex items-center justify-between gap-1 px-2 py-1.5">
                      <span className="min-w-0 truncate text-xs font-bold" title={p.label}>
                        {p.label}{" "}
                        <span className="font-normal text-gray-400">
                          · {fmtDur(p.duration)} · {fmtSize(p.size)}
                        </span>
                      </span>
                      <a
                        href={absUrl(p.url)}
                        download={`${p.label}.mp4`}
                        className="shrink-0 rounded px-1 py-0.5 text-xs hover:bg-gray-100"
                        title={`Download ${p.label}.mp4`}
                      >
                        ⬇
                      </a>
                    </div>
                  </div>
                ))}
              </div>
            </>
          )}
        </div>
      )}
    </div>
  );
}
