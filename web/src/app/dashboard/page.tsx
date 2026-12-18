"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";

const API = "/backend"; // same-origin proxy: checks login, adds the API key

type Channel = { id: number; name: string; language: string };

type Video = {
  id: number;
  status: string;
  youtube_url?: string | null;
};

export default function DashboardPage() {
  const [channels, setChannels] = useState<Channel[]>([]);
  const [videos, setVideos] = useState<Video[]>([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      const [chRes, vRes] = await Promise.all([
        fetch(`${API}/channels`, { cache: "no-store" }),
        fetch(`${API}/videos`, { cache: "no-store" }),
      ]);
      setChannels(chRes.ok ? await chRes.json() : []);
      setVideos(vRes.ok ? await vRes.json() : []);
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

  // Published is the final status, so it isn't double-counted as Generated.
  const published = videos.filter((v) => v.youtube_url).length;
  const generated = videos.filter((v) => v.status === "rendered" && !v.youtube_url).length;
  const inProgress = videos.filter((v) =>
    ["scripting", "voicing", "rendering"].includes(v.status)
  ).length;

  const stats = [
    { label: "Channels", value: channels.length, icon: "📺", href: "/channels" },
    { label: "Videos", value: videos.length, icon: "🎬", href: "/videos" },
    { label: "In progress", value: inProgress, icon: "⚙️", href: "/videos" },
    { label: "Generated", value: generated, icon: "✅", href: "/videos" },
    { label: "Published", value: published, icon: "▶", href: "/videos" },
  ];

  return (
    <main className="mx-auto w-full max-w-6xl p-4">
      {/* Hero */}
      <section className="relative overflow-hidden rounded-xl bg-gradient-to-r from-slate-900 via-indigo-950 to-violet-900 px-5 py-3.5 text-white shadow-md">
        <div className="pointer-events-none absolute -right-10 -top-16 h-40 w-40 rounded-full bg-fuchsia-500/20 blur-3xl" />
        <div className="relative flex flex-wrap items-center justify-between gap-3">
          <div className="min-w-0">
            <p className="text-[10px] font-bold uppercase tracking-[0.2em] text-indigo-300">
              Faceless YouTube Automation
            </p>
            <h1 className="text-lg font-extrabold leading-snug">
              One topic → a finished YouTube video, automatically.
            </h1>
            <p className="text-xs text-indigo-100/80">Script → voice → visuals → video → publish.</p>
          </div>
          <div className="flex shrink-0 flex-wrap gap-2">
            <Link
              href="/videos/new"
              className="rounded-lg bg-white px-4 py-2 text-sm font-bold text-indigo-700 shadow transition hover:bg-indigo-50"
            >
              ➕ Create a video
            </Link>
            <Link
              href="/videos"
              className="rounded-lg border border-white/30 px-4 py-2 text-sm font-bold text-white transition hover:bg-white/10"
            >
              View videos →
            </Link>
          </div>
        </div>
      </section>

      {/* Stats */}
      <section className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-5">
        {stats.map((s) => (
          <Link
            key={s.label}
            href={s.href}
            className="flex items-center justify-between rounded-xl border border-gray-100 bg-white px-3.5 py-2.5 shadow-sm transition hover:border-indigo-200 hover:shadow"
          >
            <span>
              <span className="block text-[10px] font-bold uppercase tracking-wide text-gray-400">
                {s.label}
              </span>
              <span className="text-2xl font-extrabold leading-tight text-slate-900">
                {loading ? "…" : s.value}
              </span>
            </span>
            <span className="text-lg">{s.icon}</span>
          </Link>
        ))}
      </section>

      {/* First-run guidance only */}
      {!loading && channels.length === 0 && (
        <div className="mt-4 rounded-xl border border-dashed border-gray-300 bg-white/60 p-6 text-center">
          <p className="font-bold text-slate-800">📺 No channels yet</p>
          <p className="mt-1 text-sm text-gray-500">
            Create your first channel to start publishing faceless videos.
          </p>
          <Link
            href="/channels/new"
            className="mt-3 inline-block rounded-lg bg-gradient-to-r from-indigo-500 to-violet-500 px-4 py-2 text-sm font-bold text-white shadow-md shadow-indigo-500/25 transition hover:opacity-90"
          >
            ➕ Create your first channel
          </Link>
        </div>
      )}
    </main>
  );
}
