"use client";

import { useEffect, useRef, useState } from "react";
import { Button, Input } from "../../components/ui";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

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
    pollRef.current = setInterval(tick, 3000);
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
  const tabBtn = (active: boolean) =>
    `rounded-xl border px-4 py-3 text-left transition ${
      active
        ? "border-indigo-500 bg-indigo-50 ring-2 ring-indigo-200"
        : "border-gray-300 bg-white hover:border-indigo-300"
    }`;

  return (
    <div className="mx-auto max-w-6xl p-6">
      <h1 className="text-2xl font-bold">✂️ Shot Splitter</h1>
      <p className="mt-1 max-w-2xl text-sm text-gray-500">
        Upload a video or paste a YouTube URL, choose how many shots you want — it splits the
        video into <b>Part-01, Part-02, …</b> in sequence so you always know the order. Then
        download the parts (or assign them straight into a video&apos;s empty scenes).
      </p>

      <form
        onSubmit={start}
        className="mt-4 space-y-3 rounded-xl border bg-white p-4 shadow-sm"
      >
        {error && <p className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600">{error}</p>}
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          <button type="button" onClick={() => setSourceTab("url")} className={tabBtn(sourceTab === "url")}>
            <span className="block text-sm font-bold">🔗 YouTube URL</span>
            <span className="mt-0.5 block text-xs text-gray-500">Downloads up to 1080p in the worker.</span>
          </button>
          <button type="button" onClick={() => setSourceTab("upload")} className={tabBtn(sourceTab === "upload")}>
            <span className="block text-sm font-bold">⬆️ Upload video</span>
            <span className="mt-0.5 block text-xs text-gray-500">MP4/MOV/MKV/WebM etc., up to ~500 MB.</span>
          </button>
        </div>

        {sourceTab === "url" ? (
          <>
            <label className="block text-sm font-medium">YouTube URL</label>
            <Input
              placeholder="https://www.youtube.com/watch?v=…"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
            />
            <p className="-mt-1 text-xs text-gray-400">
              If YouTube blocks the server download (bot check), download the video on your
              device and use the Upload tab instead — same result.
            </p>
          </>
        ) : (
          <>
            <label className="block text-sm font-medium">Video file</label>
            <div className="flex flex-wrap items-center gap-2">
              <label className="cursor-pointer rounded-md border px-3 py-1.5 text-sm hover:bg-gray-100">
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
                <span className="text-sm text-gray-600">
                  {file.name} ({fmtSize(file.size)})
                </span>
              )}
            </div>
          </>
        )}

        <label className="block text-sm font-medium">How many shots?</label>
        <Input
          type="number"
          min={1}
          max={100}
          step={1}
          value={count}
          onChange={(e) => setCount(Number(e.target.value))}
        />
        <p className="-mt-1 text-xs text-gray-400">
          The video is split evenly into exactly this many parts: Part-01 … Part-{String(Math.max(1, Math.min(100, Number(count) || 1))).padStart(2, "0")}.
        </p>

        <Button type="submit" disabled={starting || !!busy}>
          {starting ? "Starting…" : busy ? "Splitting…" : "✂️ Split into shots"}
        </Button>
      </form>

      {job && (
        <div className="mt-4 rounded-xl border bg-white p-4 shadow-sm">
          <div className="flex flex-wrap items-center gap-3">
            <span className="text-sm font-bold">
              Job #{job.job_id} — {job.status}
              {job.progress != null && busy ? ` · ${job.progress}%` : ""}
            </span>
            {job.progress != null && busy && (
              <span className="h-2 w-48 overflow-hidden rounded bg-gray-200">
                <span
                  className="block h-full bg-indigo-500 transition-all"
                  style={{ width: `${job.progress}%` }}
                />
              </span>
            )}
          </div>
          {job.error && <p className="mt-2 text-sm text-red-600">{job.error}</p>}
          {job.log && (
            <pre className="mt-2 max-h-40 overflow-auto rounded bg-gray-50 p-2 font-mono text-[11px] text-gray-600">
              {job.log}
            </pre>
          )}

          {job.manifest && (
            <div className="mt-4">
              <div className="flex flex-wrap items-center gap-3">
                <p className="text-sm font-bold">
                  {job.manifest.count} shots · source length {fmtDur(job.manifest.duration)}
                </p>
                {job.manifest.zip_url && (
                  <a
                    href={absUrl(job.manifest.zip_url)}
                    download
                    className="rounded-md bg-blue-600 px-3 py-1.5 text-sm font-bold text-white hover:bg-blue-700"
                  >
                    ⬇ Download all (.zip)
                  </a>
                )}
              </div>

              <div className="mt-3 flex flex-wrap items-center gap-2 rounded-lg border border-indigo-100 bg-indigo-50/70 p-3">
                <label className="text-sm font-medium">Assign parts in order to a video:</label>
                <select
                  className="rounded-md border border-gray-300 p-1.5 text-sm"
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
                  className="rounded-md bg-indigo-600 px-3 py-1.5 text-sm font-bold text-white hover:bg-indigo-700 disabled:opacity-50"
                >
                  Assign Part-01… to empty scenes
                </button>
                {assignMsg && <span className="text-sm font-semibold text-green-700">{assignMsg}</span>}
              </div>

              <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {job.manifest.parts.map((p) => (
                  <div key={p.index} className="overflow-hidden rounded-xl border bg-white shadow-sm">
                    {p.thumb_url ? (
                      // eslint-disable-next-line @next/next/no-img-element
                      <img src={absUrl(p.thumb_url)} alt={p.label} className="aspect-video w-full object-cover" />
                    ) : (
                      <div className="flex aspect-video w-full items-center justify-center bg-gray-100 text-sm font-bold text-gray-400">
                        {p.label}
                      </div>
                    )}
                    <div className="p-3">
                      <p className="font-bold">
                        {p.label} <span className="text-xs font-normal text-gray-400">· {fmtDur(p.duration)} · {fmtSize(p.size)}</span>
                      </p>
                      <video controls preload="metadata" src={absUrl(p.url)} className="mt-2 w-full rounded" />
                      <a
                        href={absUrl(p.url)}
                        download={`${p.label}.mp4`}
                        className="mt-2 inline-block rounded-md border px-3 py-1 text-sm hover:bg-gray-100"
                      >
                        ⬇ Download {p.label}.mp4
                      </a>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
