"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

type Video = {
  id: number;
  topic: string;
  status: string;
  title?: string | null;
  channel_id?: number;
  youtube_url?: string | null;
  created_at?: string | null;
};

type ChannelLite = { id: number; name: string };

const STATUS_STYLES: Record<string, string> = {
  draft: "bg-gray-100 text-gray-700",
  scripting: "bg-yellow-100 text-yellow-800",
  scripted: "bg-blue-100 text-blue-800",
  voicing: "bg-yellow-100 text-yellow-800",
  voiced: "bg-blue-100 text-blue-800",
  visuals_ready: "bg-indigo-100 text-indigo-800",
  rendering: "bg-yellow-100 text-yellow-800",
  rendered: "bg-green-100 text-green-800",
  failed: "bg-red-100 text-red-800",
};

// Short, proper pipeline stage names
const STATUS_LABELS: Record<string, string> = {
  draft: "Draft",
  scripting: "Scripting…",
  scripted: "Script Ready",
  voicing: "Voicing…",
  voiced: "Voice Ready",
  visuals_ready: "Visual Ready",
  rendering: "Generating…",
  rendered: "Generated",
  failed: "Failed",
};

function fmtDate(iso?: string | null) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleString(undefined, {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export default function VideosPage() {
  const router = useRouter();
  const [videos, setVideos] = useState<Video[]>([]);
  const [channels, setChannels] = useState<ChannelLite[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [channelFilter, setChannelFilter] = useState<number | null>(null);

  useEffect(() => {
    const pid = Number(new URLSearchParams(window.location.search).get("channel_id"));
    if (pid) setChannelFilter(pid);
    fetch(`${API}/videos`)
      .then((r) => {
        if (!r.ok) throw new Error(`API error ${r.status}`);
        return r.json();
      })
      .then(setVideos)
      .catch((e) =>
        setError(e instanceof Error ? e.message : "Failed to load videos")
      )
      .finally(() => setLoading(false));
    fetch(`${API}/channels`)
      .then((r) => (r.ok ? r.json() : []))
      .then(setChannels)
      .catch(() => setChannels([]));
  }, []);

  const channelNames: Record<number, string> = Object.fromEntries(
    channels.map((c) => [c.id, c.name])
  );
  const visible = channelFilter
    ? videos.filter((v) => v.channel_id === channelFilter)
    : videos;

  const onChannelChange = (value: string) => {
    const v = value ? Number(value) : null;
    setChannelFilter(v);
    const u = new URL(window.location.href);
    if (v) u.searchParams.set("channel_id", String(v));
    else u.searchParams.delete("channel_id");
    window.history.replaceState({}, "", `${u.pathname}${u.search}`);
  };

  return (
    <div className="mx-auto max-w-6xl p-6">
      <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold text-slate-900">🎬 Videos</h1>
          <p className="mt-0.5 text-sm text-gray-500">
            {visible.length} video{visible.length === 1 ? "" : "s"}
            {channelFilter
              ? ` under ${channelNames[channelFilter] || `#${channelFilter}`}`
              : " across all channels"}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={channelFilter ?? ""}
            onChange={(e) => onChannelChange(e.target.value)}
            className="rounded-xl border border-gray-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700 shadow-sm focus:border-indigo-400 focus:outline-none focus:ring-2 focus:ring-indigo-200"
            title="Filter videos by channel"
          >
            <option value="">📺 All Channels</option>
            {channels.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
          <Link
            href={channelFilter ? `/videos/new?channel_id=${channelFilter}` : "/videos/new"}
            className="rounded-xl bg-gradient-to-r from-indigo-500 to-violet-500 px-4 py-2 text-sm font-bold text-white shadow-md shadow-indigo-500/25 transition hover:opacity-90"
          >
            ➕ New video
          </Link>
        </div>
      </div>

      {error && <p className="mb-4 text-sm text-red-600">{error}</p>}

      {loading ? (
        <p>Loading…</p>
      ) : visible.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-gray-300 bg-white p-10 text-center text-gray-500">
          <p className="text-4xl">🎬</p>
          <p className="mt-3 font-bold text-slate-700">
            {channelFilter ? "No videos under this channel yet" : "No videos yet"}
          </p>
          <p className="mt-2">
            <Link
              href={channelFilter ? `/videos/new?channel_id=${channelFilter}` : "/videos/new"}
              className="font-semibold text-indigo-600 underline"
            >
              {channelFilter ? "Create a video for this channel" : "Create your first video"}
            </Link>
          </p>
        </div>
      ) : (
        <div className="overflow-x-auto rounded-2xl border border-gray-100 bg-white shadow-sm">
          <table className="min-w-full text-sm">
            <thead>
              <tr className="bg-slate-50 text-left text-[11px] font-bold uppercase tracking-wider text-gray-400">
                <th className="px-4 py-3">S.No</th>
                <th className="px-4 py-3">Date</th>
                <th className="px-4 py-3">Video Name</th>
                <th className="px-4 py-3">Channel</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3" />
              </tr>
            </thead>
            <tbody>
              {visible.map((v, i) => (
                <tr
                  key={v.id}
                  onClick={() => router.push(`/videos/${v.id}`)}
                  className="cursor-pointer border-t border-gray-100 transition hover:bg-indigo-50/50"
                >
                  <td className="px-4 py-3 font-semibold text-slate-400">{i + 1}</td>
                  <td className="whitespace-nowrap px-4 py-3 text-gray-500">
                    {fmtDate(v.created_at)}
                  </td>
                  <td className="max-w-md px-4 py-3">
                    <p className="truncate font-semibold text-slate-800" title={v.title || v.topic}>
                      {v.title || v.topic}
                    </p>
                    {v.title && v.topic !== v.title && (
                      <p className="truncate text-xs text-gray-400" title={v.topic}>
                        {v.topic}
                      </p>
                    )}
                  </td>
                  <td className="whitespace-nowrap px-4 py-3">
                    <span className="inline-flex items-center gap-1.5 rounded-full bg-indigo-50 px-2.5 py-1 text-xs font-bold text-indigo-700">
                      📺 {channelNames[v.channel_id ?? -1] || (v.channel_id ? `#${v.channel_id}` : "—")}
                    </span>
                  </td>
                  <td className="whitespace-nowrap px-4 py-3">
                    <span
                      className={`rounded-full px-2.5 py-1 text-xs font-bold ${
                        STATUS_STYLES[v.status] || "bg-gray-100 text-gray-700"
                      }`}
                    >
                      {STATUS_LABELS[v.status] || v.status}
                    </span>
                    {v.youtube_url && (
                      <a
                        href={v.youtube_url}
                        target="_blank"
                        rel="noreferrer"
                        onClick={(e) => e.stopPropagation()}
                        className="ml-1.5 inline-flex items-center gap-1 rounded-full bg-red-50 px-2.5 py-1 text-xs font-bold text-red-600 ring-1 ring-red-100 hover:bg-red-100"
                        title="Published on YouTube — watch"
                      >
                        ▶ Published
                      </a>
                    )}
                  </td>
                  <td className="px-4 py-3 text-lg text-gray-300">›</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
