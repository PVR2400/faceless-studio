"use client";

import { useState } from "react";

type Track = {
  title: string;
  creator: string;
  duration: number | null;
  url: string;
  license: string;
};

function fmtDuration(s: number | null) {
  if (!s) return "—";
  return `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
}

export default function MusicPicker({
  onUseUrl,
  onGenerate,
}: {
  onUseUrl: (url: string, title: string) => Promise<void> | void;
  onGenerate: (mood: string, seconds: number) => Promise<void> | void;
}) {
  const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
  const [query, setQuery] = useState("");
  const [tracks, setTracks] = useState<Track[] | null>(null);
  const [searching, setSearching] = useState(false);
  const [usingUrl, setUsingUrl] = useState<string | null>(null);
  const [mood, setMood] = useState("calm documentary");
  const [seconds, setSeconds] = useState(60);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [doneMsg, setDoneMsg] = useState<string | null>(null);

  const search = async () => {
    setError(null);
    setSearching(true);
    try {
      const res = await fetch(
        `${API}/music/search?q=${encodeURIComponent(query)}`
      );
      if (!res.ok) {
        const b = await res.json().catch(() => ({}));
        throw new Error(b?.detail || `Search failed (${res.status})`);
      }
      const data = await res.json();
      setTracks(data.tracks || []);
      if (!data.tracks?.length) setError("No tracks found — try different keywords.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Search failed");
    } finally {
      setSearching(false);
    }
  };

  const use = async (track: Track) => {
    setError(null);
    setDoneMsg(null);
    setUsingUrl(track.url);
    try {
      await onUseUrl(track.url, track.title);
      setDoneMsg(`🎵 Set: ${track.title}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not use that track");
    } finally {
      setUsingUrl(null);
    }
  };

  const generate = async () => {
    setError(null);
    setDoneMsg(null);
    setGenerating(true);
    try {
      await onGenerate(mood, seconds);
      setDoneMsg(`🎵 Generated "${mood}" track (${seconds}s, loops seamlessly)`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Generation failed");
    } finally {
      setGenerating(false);
    }
  };

  return (
    <div className="mt-3 space-y-3 rounded-xl border border-indigo-100 bg-indigo-50/50 p-3">
      <p className="text-sm font-bold text-slate-800">
        🎵 Free music library <span className="font-normal text-gray-400">(CC0 — preview, then Use)</span>
      </p>
      <div className="flex flex-wrap gap-2">
        <input
          className="min-w-48 flex-1 rounded-lg border border-gray-300 p-2 text-sm"
          placeholder="Search mood/genre — e.g. calm piano documentary"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && search()}
        />
        <button
          onClick={search}
          disabled={searching}
          className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-bold text-white transition hover:bg-slate-700 disabled:opacity-50"
        >
          {searching ? "Searching…" : "Search tracks"}
        </button>
      </div>

      {tracks && tracks.length > 0 && (
        <div className="max-h-64 space-y-2 overflow-y-auto pr-1">
          {tracks.map((t) => (
            <div
              key={t.url}
              className="flex flex-wrap items-center gap-3 rounded-lg border border-gray-200 bg-white px-3 py-2"
            >
              <div className="min-w-44 flex-1">
                <p className="truncate text-sm font-semibold text-slate-800">{t.title}</p>
                <p className="text-xs text-gray-400">
                  {t.creator || "Unknown artist"} · {t.license} · {fmtDuration(t.duration)}
                </p>
              </div>
              <audio controls preload="none" src={t.url} className="h-8 w-52" />
              <button
                onClick={() => use(t)}
                disabled={usingUrl === t.url}
                className="rounded-lg bg-gradient-to-r from-indigo-500 to-violet-500 px-3 py-1.5 text-xs font-bold text-white shadow-sm transition hover:opacity-90 disabled:opacity-50"
              >
                {usingUrl === t.url ? "Setting…" : "Use track"}
              </button>
            </div>
          ))}
        </div>
      )}

      <div className="border-t border-indigo-100 pt-3">
        <p className="text-sm font-bold text-slate-800">
          ✨ Generate original track{" "}
          <span className="font-normal text-gray-400">(free, synthesized loop)</span>
        </p>
        <div className="mt-2 flex flex-wrap gap-2">
          <input
            className="min-w-44 flex-1 rounded-lg border border-gray-300 p-2 text-sm"
            placeholder="Mood — calm documentary, tense, uplifting, sad…"
            value={mood}
            onChange={(e) => setMood(e.target.value)}
          />
          <select
            className="rounded-lg border border-gray-300 p-2 text-sm"
            value={seconds}
            onChange={(e) => setSeconds(Number(e.target.value))}
          >
            <option value={30}>30s loop</option>
            <option value={60}>60s loop</option>
            <option value={120}>120s loop</option>
          </select>
          <button
            onClick={generate}
            disabled={generating}
            className="rounded-lg bg-gradient-to-r from-fuchsia-500 to-pink-500 px-4 py-2 text-sm font-bold text-white shadow-sm transition hover:opacity-90 disabled:opacity-50"
          >
            {generating ? "Composing…" : "✨ Generate track"}
          </button>
        </div>
      </div>

      {doneMsg && <p className="text-sm font-semibold text-green-600">{doneMsg}</p>}
      {error && <p className="text-sm text-red-600">{error}</p>}
    </div>
  );
}
