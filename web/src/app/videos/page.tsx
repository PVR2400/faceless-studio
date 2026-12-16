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
        <div className="overflow-hidden rounded-2xl border border-gray-100 bg-white shadow-sm">
          {visible.map((v) => (
            <div
              key={v.id}
              onClick={() => router.push(`/videos/${v.id}`)}
              className="flex cursor-pointer items-center gap-3 border-b border-gray-50 px-4 py-3.5 transition last:border-b-0 hover:bg-indigo-50/50"
            >
              <div className="min-w-0 flex-1">
                <p className="truncate font-semibold text-slate-800" title={v.title || v.topic}>
                  {v.title || v.topic}
                </p>
                <p className="truncate text-sm text-gray-500" title={v.topic}>
                  {v.topic}
                  {v.created_at
                    ? ` · ${new Date(v.created_at).toLocaleDateString()}`
                    : ""}
                </p>
                <p className="mt-1">
                  <span className="inline-flex items-center gap-1.5 rounded-full bg-indigo-50 px-2.5 py-1 text-xs font-bold text-indigo-700">
                    📺 {channelNames[v.channel_id ?? -1] || (v.channel_id ? `#${v.channel_id}` : "—")}
                  </span>
                </p>
              </div>
              <StatusPill status={v.status} youtubeUrl={v.youtube_url} />
              <span className="text-lg text-gray-300">›</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
