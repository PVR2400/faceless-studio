"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { voiceLabel } from "../../lib/voices";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

type Channel = {
  id: number;
  name: string;
  language: string;
  tts_provider: string;
  voice_id?: string | null;
  tts_model?: string | null;
  tts_pace?: number | null;
  music_url?: string | null;
  watermark_text?: string | null;
  watermark_type?: string | null;
  style_prompt?: string;
};

type Video = { id: number; status: string };

type ProfileDraft = {
  name: string;
  language: string;
  tts_provider: string;
  style_prompt: string;
};

const AVATAR_GRADIENTS = [
  "from-indigo-500 to-violet-500",
  "from-fuchsia-500 to-pink-500",
  "from-cyan-500 to-blue-500",
  "from-amber-500 to-orange-500",
  "from-emerald-500 to-teal-500",
];

const selectClass = "rounded-lg border border-gray-300 p-2 text-sm";
const inputClass =
  "w-full rounded-lg border border-gray-300 p-2 text-sm focus:border-indigo-400 focus:outline-none focus:ring-2 focus:ring-indigo-200";

export default function DashboardPage() {
  const [channels, setChannels] = useState<Channel[]>([]);
  const [videos, setVideos] = useState<Video[]>([]);
  const [loading, setLoading] = useState(true);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [drafts, setDrafts] = useState<Record<number, ProfileDraft>>({});
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [chRes, vRes] = await Promise.all([
        fetch(`${API}/channels`),
        fetch(`${API}/videos`),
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

  const startEdit = (ch: Channel) => {
    setDrafts((prev) => ({
      ...prev,
      [ch.id]: {
        name: ch.name,
        language: ch.language,
        tts_provider: ch.tts_provider,
        style_prompt: ch.style_prompt || "",
      },
    }));
    setEditingId(ch.id);
    setError(null);
  };

  const saveEdit = async (ch: Channel) => {
    const d = drafts[ch.id];
    if (!d) return;
    setError(null);
    const res = await fetch(`${API}/channels/${ch.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(d),
    });
    if (res.ok) {
      setEditingId(null);
      await load();
    } else {
      setError(`Save failed (${res.status})`);
    }
  };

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

      {/* Channels */}
      <section className="mt-8">
        <h2 className="mb-4 text-xl font-extrabold text-slate-900">Your Channels</h2>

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
        ) : (
          <div className="space-y-2">
            {channels.map((ch, i) => (
              <article
                key={ch.id}
                className="rounded-2xl border border-gray-100 bg-white px-4 py-3 shadow-sm transition hover:shadow-md"
              >
                <div className="flex flex-nowrap items-center gap-x-3 gap-y-2">
                  <div
                    className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br text-base font-extrabold text-white shadow-sm ${
                      AVATAR_GRADIENTS[i % AVATAR_GRADIENTS.length]
                    }`}
                  >
                    {ch.name.trim().charAt(0).toUpperCase() || "?"}
                  </div>
                  <h3 className="truncate font-extrabold leading-tight text-slate-900">
                    {ch.name}
                  </h3>
                  <span className="hidden shrink-0 text-xs text-gray-400 sm:inline">
                    {ch.language} · {ch.tts_provider}
                  </span>
                  <span className="shrink-0 rounded-full bg-indigo-50 px-2.5 py-0.5 text-xs font-semibold text-indigo-700">
                    🎙 {voiceLabel(ch.tts_model || "bulbul:v3", ch.voice_id)}
                  </span>
                  <span className="hidden shrink-0 rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-600 lg:inline-block">
                    {ch.tts_model || "bulbul:v3"} · {ch.tts_pace || 1.0}×
                  </span>
                  <span
                    className={`hidden shrink-0 rounded-full px-2.5 py-0.5 text-xs font-semibold lg:inline-block ${
                      ch.music_url
                        ? "bg-fuchsia-50 text-fuchsia-700"
                        : "bg-gray-50 text-gray-400"
                    }`}
                  >
                    🎵 {ch.music_url ? "Music set" : "No music"}
                  </span>
                  {ch.watermark_text && (
                    <span className="hidden shrink-0 rounded-full bg-cyan-50 px-2.5 py-0.5 text-xs font-semibold text-cyan-700 lg:inline-block">
                      💧 {ch.watermark_text} ({ch.watermark_type || "static"})
                    </span>
                  )}
                  {ch.style_prompt && (
                    <span className="hidden min-w-0 max-w-56 truncate text-xs text-gray-400 2xl:inline-block">
                      {ch.style_prompt}
                    </span>
                  )}
                  <span className="ml-auto flex shrink-0 items-center gap-2">
                    <Link
                      href="/channels"
                      className="hidden text-xs font-bold text-indigo-600 hover:underline lg:inline"
                    >
                      Voice & music settings →
                    </Link>
                    <Link
                      href={`/videos?channel_id=${ch.id}`}
                      className="rounded-lg border border-indigo-200 bg-indigo-50 px-2.5 py-1 text-xs font-bold text-indigo-700 transition hover:bg-indigo-100"
                    >
                      🎬 Videos
                    </Link>
                    <button
                      onClick={() =>
                        editingId === ch.id ? setEditingId(null) : startEdit(ch)
                      }
                      className="rounded-lg border px-2.5 py-1 text-xs font-bold text-slate-600 transition hover:bg-slate-900 hover:text-white"
                    >
                      {editingId === ch.id ? "Cancel" : "✏️ Edit"}
                    </button>
                    <Link
                      href={`/videos/new?channel_id=${ch.id}`}
                      className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-bold text-white transition hover:bg-slate-700"
                    >
                      + New video
                    </Link>
                  </span>
                </div>

                {editingId === ch.id && drafts[ch.id] ? (
                  <div className="mt-4 space-y-2 rounded-2xl bg-slate-50 p-3">
                    <input
                      className={inputClass}
                      value={drafts[ch.id].name}
                      onChange={(e) =>
                        setDrafts((p) => ({
                          ...p,
                          [ch.id]: { ...p[ch.id], name: e.target.value },
                        }))
                      }
                      placeholder="Channel name"
                    />
                    <div className="flex gap-2">
                      <select
                        className={selectClass}
                        value={drafts[ch.id].language}
                        onChange={(e) =>
                          setDrafts((p) => ({
                            ...p,
                            [ch.id]: { ...p[ch.id], language: e.target.value },
                          }))
                        }
                      >
                        <option value="te-IN">Telugu (te-IN)</option>
                        <option value="en-IN">English — India</option>
                        <option value="en-US">English — US</option>
                      </select>
                      <select
                        className={selectClass}
                        value={drafts[ch.id].tts_provider}
                        onChange={(e) =>
                          setDrafts((p) => ({
                            ...p,
                            [ch.id]: { ...p[ch.id], tts_provider: e.target.value },
                          }))
                        }
                      >
                        <option value="sarvam">Sarvam</option>
                        <option value="elevenlabs">ElevenLabs (later)</option>
                      </select>
                    </div>
                    <textarea
                      className={inputClass}
                      rows={3}
                      value={drafts[ch.id].style_prompt}
                      onChange={(e) =>
                        setDrafts((p) => ({
                          ...p,
                          [ch.id]: { ...p[ch.id], style_prompt: e.target.value },
                        }))
                      }
                      placeholder="Style prompt — tone, audience, format rules…"
                    />
                    <div className="flex items-center gap-2">
                      <button
                        onClick={() => saveEdit(ch)}
                        className="rounded-lg bg-gradient-to-r from-indigo-500 to-violet-500 px-4 py-1.5 text-sm font-bold text-white shadow-md transition hover:opacity-90"
                      >
                        Save changes
                      </button>
                      <button
                        onClick={() => setEditingId(null)}
                        className="rounded-lg border px-3 py-1.5 text-sm font-semibold text-slate-600 hover:bg-white"
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                ) : null}
              </article>
            ))}
          </div>
        )}
      </section>
    </main>
  );
}
