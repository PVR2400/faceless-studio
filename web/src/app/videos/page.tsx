"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { PageHeader, StatusPill, EmptyState } from "../../components/ui";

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
    <div className="mx-auto w-full max-w-[1400px] p-6">
      <PageHeader
        icon="🎬"
        title="Videos"
        subtitle={`${visible.length} shown · ${videos.length} total`}
        actions={
          <>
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
              className="inline-block rounded-xl bg-gradient-to-r from-indigo-500 to-violet-500 px-5 py-2.5 text-sm font-bold text-white shadow-lg shadow-indigo-500/25 transition hover:opacity-90"
            >
              ➕ Create a video
            </Link>
          }
        />
      ) : (
        <div className="overflow-x-auto rounded-2xl border border-gray-100 bg-white shadow-sm">
          <table className="min-w-[1080px] text-sm">
            <thead>
              <tr className="bg-slate-50 text-left text-[11px] font-bold uppercase tracking-wider text-gray-400">
                <th className="px-4 py-3">S.No</th>
                <th className="px-4 py-3">Date</th>
                <th className="px-4 py-3">Title</th>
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
                  <td className="px-4 py-3.5 font-semibold text-slate-400">{i + 1}</td>
                  <td className="whitespace-nowrap px-4 py-3.5 text-gray-500">
                    {fmtDate(v.created_at)}
                  </td>
                  <td className="whitespace-nowrap px-4 py-3.5 font-semibold text-slate-800" title={v.title || v.topic}>
                    {v.title || v.topic}
                  </td>
                  <td className="whitespace-nowrap px-4 py-3.5">
                    <span className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-full bg-indigo-50 px-2.5 py-1 text-xs font-bold text-indigo-700">
                      📺 {channelNames[v.channel_id ?? -1] || (v.channel_id ? `#${v.channel_id}` : "—")}
                    </span>
                  </td>
                  <td className="whitespace-nowrap px-4 py-3.5">
                    <StatusPill status={v.status} youtubeUrl={v.youtube_url} />
                  </td>
                  <td className="whitespace-nowrap px-4 py-3.5 text-right">
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        deleteVideo(v);
                      }}
                      title="Delete this video"
                      className="mr-2 rounded-lg px-2 py-1 text-sm text-gray-400 transition hover:bg-red-50 hover:text-red-600"
                    >
                      🗑
                    </button>
                    <span className="text-lg text-gray-300">›</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
