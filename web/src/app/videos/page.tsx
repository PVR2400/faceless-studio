"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { PageHeader, SegmentedTabs, SearchInput, EmptyState, StatusPill } from "../../components/ui";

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

type StatusTab = "all" | "progress" | "generated" | "published";

const IN_PROGRESS = ["scripting", "voicing", "rendering"];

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
  const [statusTab, setStatusTab] = useState<StatusTab>("all");
  const [query, setQuery] = useState("");
  const [openMenuId, setOpenMenuId] = useState<number | null>(null);

  useEffect(() => {
    const pid = Number(new URLSearchParams(window.location.search).get("channel_id"));
    if (pid) setChannelFilter(pid);
    fetch(`${API}/videos`, { cache: "no-store" })
      .then((r) => {
        if (!r.ok) throw new Error(`API error ${r.status}`);
        return r.json();
      })
      .then(setVideos)
      .catch((e) =>
        setError(e instanceof Error ? e.message : "Failed to load videos")
      )
      .finally(() => setLoading(false));
    fetch(`${API}/channels`, { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : []))
      .then(setChannels)
      .catch(() => setChannels([]));
  }, []);

  const channelNames: Record<number, string> = Object.fromEntries(
    channels.map((c) => [c.id, c.name])
  );

  const byChannel = useMemo(
    () => (channelFilter ? videos.filter((v) => v.channel_id === channelFilter) : videos),
    [videos, channelFilter]
  );

  const counts = useMemo(
    () => ({
      all: byChannel.length,
      progress: byChannel.filter((v) => IN_PROGRESS.includes(v.status)).length,
      generated: byChannel.filter((v) => v.status === "rendered").length,
      published: byChannel.filter((v) => !!v.youtube_url).length,
    }),
    [byChannel]
  );

  const visible = useMemo(() => {
    let rows = byChannel;
    if (statusTab === "progress") rows = rows.filter((v) => IN_PROGRESS.includes(v.status));
    else if (statusTab === "generated") rows = rows.filter((v) => v.status === "rendered");
    else if (statusTab === "published") rows = rows.filter((v) => !!v.youtube_url);
    const q = query.trim().toLowerCase();
    if (q)
      rows = rows.filter(
        (v) =>
          (v.title || "").toLowerCase().includes(q) ||
          v.topic.toLowerCase().includes(q) ||
          (channelNames[v.channel_id ?? -1] || "").toLowerCase().includes(q)
      );
    return rows;
  }, [byChannel, statusTab, query, channelNames]);

  const onChannelChange = (value: string) => {
    const v = value ? Number(value) : null;
    setChannelFilter(v);
    const u = new URL(window.location.href);
    if (v) u.searchParams.set("channel_id", String(v));
    else u.searchParams.delete("channel_id");
    window.history.replaceState({}, "", `${u.pathname}${u.search}`);
  };

  const remove = async (v: Video) => {
    setOpenMenuId(null);
    if (!confirm(`Delete "${v.title || v.topic}"? This cannot be undone.`)) return;
    const res = await fetch(`${API}/videos/${v.id}`, { method: "DELETE" });
    if (res.ok) {
      setVideos((prev) => prev.filter((x) => x.id !== v.id));
    } else {
      setError(`Delete failed (${res.status})`);
    }
  };

  return (
    <div className="mx-auto max-w-6xl p-6">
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

      <div className="mb-4 flex flex-wrap items-center gap-3">
        <SegmentedTabs
          value={statusTab}
          onChange={setStatusTab}
          options={[
            { value: "all", label: "All", count: counts.all },
            { value: "progress", label: "In Progress", count: counts.progress },
            { value: "generated", label: "Generated", count: counts.generated },
            { value: "published", label: "Published", count: counts.published },
          ]}
        />
        <SearchInput
          value={query}
          onChange={setQuery}
          placeholder="Search title, topic or channel…"
          className="w-full max-w-xs flex-1 sm:flex-none"
        />
      </div>

      {error && <p className="mb-4 text-sm text-red-600">{error}</p>}

      {loading ? (
        <p>Loading…</p>
      ) : visible.length === 0 ? (
        <EmptyState
          icon="🎬"
          title={
            channelFilter || statusTab !== "all" || query
              ? "No videos match this filter"
              : "No videos yet"
          }
          desc={
            channelFilter || statusTab !== "all" || query
              ? "Try another channel, status tab or search."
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
          <table className="min-w-[1060px] text-sm">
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
                  <td className="px-4 py-3">
                    <p className="whitespace-nowrap font-semibold text-slate-800" title={v.title || v.topic}>
                      {v.title || v.topic}
                    </p>
                    {v.title && v.topic !== v.title && (
                      <p className="whitespace-nowrap text-xs text-gray-400" title={v.topic}>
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
                    <StatusPill status={v.status} youtubeUrl={v.youtube_url} />
                  </td>
                  <td className="relative px-4 py-3 text-right">
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        setOpenMenuId(openMenuId === v.id ? null : v.id);
                      }}
                      className="rounded-lg px-2 py-1 text-lg font-bold leading-none text-gray-400 hover:bg-gray-100 hover:text-gray-600"
                      title="Actions"
                    >
                      ⋯
                    </button>
                    {openMenuId === v.id && (
                      <>
                        <button
                          aria-hidden
                          tabIndex={-1}
                          className="fixed inset-0 z-20 cursor-default"
                          onClick={(e) => {
                            e.stopPropagation();
                            setOpenMenuId(null);
                          }}
                        />
                        <div className="absolute right-3 top-full z-30 mt-1 w-48 overflow-hidden rounded-xl border border-gray-100 bg-white p-1 text-left shadow-xl">
                          <Link
                            href={`/videos/${v.id}`}
                            onClick={() => setOpenMenuId(null)}
                            className="block rounded-lg px-3 py-2 text-sm font-semibold text-slate-700 hover:bg-indigo-50"
                          >
                            🎬 Open editor
                          </Link>
                          <Link
                            href={`/videos/${v.id}?tab=output`}
                            onClick={() => setOpenMenuId(null)}
                            className="block rounded-lg px-3 py-2 text-sm font-semibold text-slate-700 hover:bg-indigo-50"
                          >
                            🚀 Publish panel
                          </Link>
                          {v.youtube_url && (
                            <a
                              href={v.youtube_url}
                              target="_blank"
                              rel="noreferrer"
                              onClick={() => setOpenMenuId(null)}
                              className="block rounded-lg px-3 py-2 text-sm font-semibold text-slate-700 hover:bg-indigo-50"
                            >
                              ▶ Watch on YouTube
                            </a>
                          )}
                          <div className="my-1 border-t border-gray-100" />
                          <button
                            onClick={() => void remove(v)}
                            className="block w-full rounded-lg px-3 py-2 text-left text-sm font-semibold text-red-600 hover:bg-red-50"
                          >
                            🗑 Delete video
                          </button>
                        </div>
                      </>
                    )}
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
