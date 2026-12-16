"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

type Channel = { id: number; name: string; language: string };

type Video = {
  id: number;
  status: string;
  title?: string | null;
  topic: string;
  channel_id?: number;
  youtube_url?: string | null;
  created_at?: string | null;
};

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

export default function DashboardPage() {
  const router = useRouter();
  const [channels, setChannels] = useState<Channel[]>([]);
  const [videos, setVideos] = useState<Video[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [chRes, vRes] = await Promise.all([
        fetch(`${API}/channels`, { cache: "no-store" }),
        fetch(`${API}/videos`, { cache: "no-store" }),
      ]);
      setChannels(chRes.ok ? await chRes.json() : []);
      setVideos(vRes.ok ? await vRes.json() : []);
      setError(null);
    } catch {
      setChannels([]);
      setVideos([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const channelNames: Record<number, string> = Object.fromEntries(
    channels.map((c) => [c.id, c.name])
  );
  const generated = videos.filter((v) => v.status === "rendered").length;
  const inProgress = videos.filter((v) =>
    ["scripting", "voicing", "rendering"].includes(v.status)
  ).length;

  const stats = [
    { label: "Channels", value: channels.length, icon: "📺" },
    { label: "Videos", value: videos.length, icon: "🎬" },
    { label: "Generated", value: generated, icon: "✅" },
    { label: "In progress", value: inProgress, icon: "⚙️" },
  ];

  const recent = videos.slice(0, 8);

  return (
    <main className="mx-auto max-w-6xl px-4 py-6 sm:px-6 lg:px-8">
      {error && (
        <p className="mb-4 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600">
          {error}
        </p>
      )}

      {/* Hero */}
      <section className="relative overflow-hidden rounded-2xl bg-gradient-to-r from-slate-900 via-indigo-950 to-violet-900 px-5 py-4 text-white shadow-lg sm:px-7 sm:py-5">
        <div className="pointer-events-none absolute -right-10 -top-16 h-48 w-48 rounded-full bg-fuchsia-500/20 blur-3xl" />
        <div className="relative flex flex-wrap items-center justify-between gap-4">
          <div className="min-w-0">
            <p className="text-[10px] font-bold uppercase tracking-[0.2em] text-indigo-300">
              Faceless YouTube Automation
            </p>
            <h1 className="mt-1 text-xl font-extrabold leading-snug sm:text-2xl">
              Turn one topic into a finished YouTube video — automatically.
            </h1>
            <p className="mt-1 text-xs text-indigo-100/90 sm:text-sm">
              Script → voice → visuals → generated video, in minutes.
            </p>
          </div>
          <div className="flex shrink-0 flex-wrap gap-2">
            <Link
              href="/videos/new"
              className="rounded-xl bg-white px-5 py-2.5 text-sm font-bold text-indigo-700 shadow-lg transition hover:bg-indigo-50"
            >
              ➕ Create a video
            </Link>
            <Link
              href="/videos"
              className="rounded-xl border border-white/30 px-5 py-2.5 text-sm font-bold text-white transition hover:bg-white/10"
            >
              View videos →
            </Link>
          </div>
        </div>
      </section>

      {/* Stats */}
      <section className="mt-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
        {stats.map((s) => (
          <div
            key={s.label}
            className="rounded-2xl border border-gray-100 bg-white p-4 shadow-sm"
          >
            <div className="flex items-center justify-between">
              <p className="text-xs font-semibold uppercase tracking-wide text-gray-400">
                {s.label}
              </p>
              <span>{s.icon}</span>
            </div>
            <p className="mt-1 text-3xl font-extrabold text-slate-900">{s.value}</p>
          </div>
        ))}
      </section>

      {/* Quick actions */}
      <section className="mt-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[
          { href: "/videos/new", icon: "➕", tile: "from-indigo-500 to-violet-500", title: "New Video", desc: "Topic or paste your script — wizard included" },
          { href: "/shots", icon: "✂️", tile: "from-fuchsia-500 to-pink-500", title: "Shot Splitter", desc: "Split any video into Part-01…N shots" },
          { href: "/publish", icon: "🚀", tile: "from-red-500 to-rose-500", title: "Publish", desc: "Connect YouTube & publish in one click" },
          { href: "/channels", icon: "📺", tile: "from-cyan-500 to-blue-500", title: "Channels", desc: "Voices, music, watermark & style" },
        ].map((a) => (
          <Link
            key={a.href}
            href={a.href}
            className="group rounded-2xl border border-gray-100 bg-white p-4 shadow-sm transition hover:-translate-y-0.5 hover:shadow-md"
          >
            <div className={`flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br text-lg shadow-sm ${a.tile}`}>
              {a.icon}
            </div>
            <p className="mt-2.5 font-extrabold text-slate-900 group-hover:text-indigo-700">{a.title}</p>
            <p className="mt-0.5 text-xs leading-relaxed text-gray-500">{a.desc}</p>
          </Link>
        ))}
      </section>

      {/* Recent videos (channel management lives under Channels) */}
      <section className="mt-8">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-xl font-extrabold text-slate-900">Recent Videos</h2>
          <Link href="/videos" className="text-sm font-bold text-indigo-600 hover:underline">
            View all →
          </Link>
        </div>

        {loading ? (
          <p className="py-10 text-center text-gray-500">Loading…</p>
        ) : channels.length === 0 ? (
          <div className="rounded-3xl border border-dashed border-gray-300 bg-white/60 p-10 text-center">
            <p className="text-4xl">📺</p>
            <p className="mt-3 font-bold text-slate-800">No channels yet</p>
            <p className="mt-1 text-sm text-gray-500">
              Create your first channel to start publishing faceless videos.
            </p>
            <Link
              href="/channels/new"
              className="mt-5 inline-block rounded-xl bg-gradient-to-r from-indigo-500 to-violet-500 px-5 py-2.5 text-sm font-bold text-white shadow-lg shadow-indigo-500/25 transition hover:opacity-90"
            >
              Create your first channel
            </Link>
          </div>
        ) : recent.length === 0 ? (
          <div className="rounded-3xl border border-dashed border-gray-300 bg-white/60 p-10 text-center">
            <p className="text-4xl">🎬</p>
            <p className="mt-3 font-bold text-slate-800">No videos yet</p>
            <p className="mt-1 text-sm text-gray-500">
              Create your first video — the Auto-pipeline will guide you step by step.
            </p>
            <Link
              href="/videos/new"
              className="mt-5 inline-block rounded-xl bg-gradient-to-r from-indigo-500 to-violet-500 px-5 py-2.5 text-sm font-bold text-white shadow-lg shadow-indigo-500/25 transition hover:opacity-90"
            >
              ➕ Create a video
            </Link>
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
                {recent.map((v, i) => (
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
      </section>
    </main>
  );
}
