"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { PageHeader, StatusPill, EmptyState } from "../../components/ui";

const API = "/backend"; // same-origin proxy: checks login, adds the API key

type Video = {
  id: number;
  topic: string;
  status: string;
  title?: string | null;
  kind?: string | null;
  channel_id?: number;
  youtube_url?: string | null;
  created_at?: string | null;
};

type ChannelLite = { id: number; name: string };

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
  const [query, setQuery] = useState("");

  useEffect(() => {
    const pid = Number(new URLSearchParams(window.location.search).get("channel_id"));
    if (pid) setChannelFilter(pid);
    fetch(`${API}/videos`, { cache: "no-store" })
      .then((r) => {
        if (!r.ok) throw new Error(`API error ${r.status}`);
        return r.json();
      })
      .then(setVideos)
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load videos"))
      .finally(() => setLoading(false));
    fetch(`${API}/channels`, { cache: "no-store" })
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
  const q = query.trim().toLowerCase();
  const shown = q
    ? visible.filter((v) =>
        `${v.title || ""} ${v.topic} ${v.youtube_url ? "published" : v.status} ${channelNames[v.channel_id ?? -1] || ""}`
          .toLowerCase()
          .includes(q)
      )
    : visible;

  const deleteVideo = async (v: Video) => {
    const name = v.title || v.topic;
    if (!confirm(`Delete "${name}"?\n\nIts script, scenes and stored files (voice, visuals, rendered videos, thumbnail) are removed. Anything already published on YouTube stays there. This cannot be undone.`)) return;
    setError(null);
    const res = await fetch(`${API}/videos/${v.id}`, { method: "DELETE" });
    if (res.ok) setVideos((list) => list.filter((x) => x.id !== v.id));
    else setError(`Delete failed (${res.status})`);
  };

  const onChannelChange = (value: string) => {
    const v = value ? Number(value) : null;
    setChannelFilter(v);
    const u = new URL(window.location.href);
    if (v) u.searchParams.set("channel_id", String(v));
    else u.searchParams.delete("channel_id");
    window.history.replaceState({}, "", `${u.pathname}${u.search}`);
  };

  return (
    <div className="mx-auto w-full max-w-6xl p-4">
      <PageHeader
        icon="🎬"
        title="Videos"
        subtitle={`${shown.length} shown · ${videos.length} total`}
        actions={
          <>
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="🔍 Search title, status, channel…"
              className="w-56 rounded-xl border border-gray-300 bg-white px-3 py-2 text-sm shadow-sm focus:border-indigo-400 focus:outline-none focus:ring-2 focus:ring-indigo-200"
            />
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
          </>
        }
      />

      {error && <p className="mb-4 text-sm text-red-600">{error}</p>}

      {loading ? (
        <p>Loading…</p>
      ) : visible.length === 0 ? (
        <EmptyState
          icon="🎬"
          title={channelFilter ? "No videos under this channel yet" : "No videos yet"}
          desc={
            channelFilter
              ? "Create the first video for this channel — the Auto-pipeline guides you step by step."
              : "Create your first video — the Auto-pipeline guides you step by step."
          }
          action={
            <Link
              href={channelFilter ? `/videos/new?channel_id=${channelFilter}` : "/videos/new"}
              className="inline-block rounded-lg bg-gradient-to-r from-indigo-500 to-violet-500 px-4 py-2 text-sm font-bold text-white shadow-md shadow-indigo-500/25 transition hover:opacity-90"
            >
              ➕ Create a video
            </Link>
          }
        />
      ) : (
        <div className="overflow-hidden rounded-xl border border-gray-100 bg-white shadow-sm">
          <table className="w-full table-fixed text-sm">
            <thead>
              <tr className="bg-slate-50 text-left text-[10px] font-bold uppercase tracking-wider text-gray-400">
                <th className="w-10 px-3 py-2">#</th>
                <th className="hidden w-32 px-3 py-2 sm:table-cell">Date</th>
                <th className="px-3 py-2">Title</th>
                {!channelFilter && <th className="hidden w-48 px-3 py-2 md:table-cell">Channel</th>}
                <th className="w-36 px-3 py-2">Status</th>
                <th className="w-16 px-3 py-2" />
              </tr>
            </thead>
            <tbody>
              {shown.map((v, i) => (
                <tr
                  key={v.id}
                  onClick={() => router.push(`/videos/${v.id}`)}
                  className="group cursor-pointer border-t border-gray-100 transition hover:bg-indigo-50/50"
                >
                  <td className="px-3 py-2 text-xs font-semibold text-slate-400">{i + 1}</td>
                  <td className="hidden whitespace-nowrap px-3 py-2 text-xs text-gray-500 sm:table-cell">
                    {fmtDate(v.created_at)}
                  </td>
                  <td className="truncate px-3 py-2 text-base font-semibold text-slate-800" title={v.title || v.topic}>
                    {v.kind === "lesson" && <span title="Lesson video">📐 </span>}
                    {v.title || v.topic}
                  </td>
                  {!channelFilter && (
                    <td className="hidden truncate px-3 py-2 md:table-cell">
                      <span className="inline-block max-w-full truncate rounded-full bg-indigo-50 px-2 py-0.5 text-[11px] font-bold text-indigo-700">
                        📺 {channelNames[v.channel_id ?? -1] || (v.channel_id ? `#${v.channel_id}` : "—")}
                      </span>
                    </td>
                  )}
                  <td className="whitespace-nowrap px-3 py-2">
                    <StatusPill status={v.status} youtubeUrl={v.youtube_url} />
                  </td>
                  <td className="whitespace-nowrap px-3 py-2 text-right">
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        deleteVideo(v);
                      }}
                      title="Delete this video"
                      className="rounded-md px-1.5 py-0.5 text-sm text-gray-300 transition hover:bg-red-50 hover:text-red-600 group-hover:text-gray-500"
                    >
                      🗑
                    </button>
                    <span className="ml-1 text-gray-300">›</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {shown.length === 0 && (
            <p className="border-t border-gray-100 px-4 py-6 text-center text-sm text-gray-500">
              No videos match “{query}”.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
