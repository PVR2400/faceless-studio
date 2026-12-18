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
  const API = "/backend"; // same-origin proxy: checks login, adds the API key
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
    <div className="mt-2 space-y-2 rounded-lg border border-indigo-100 bg-indigo-50/50 p-2.5">
      <p className="text-xs font-bold text-slate-800">
        🎵 Free music library <span className="font-normal text-gray-400">(CC0 — preview, then Use)</span>
      </p>
      <div className="flex flex-wrap gap-1.5">
        <input
          className="min-w-40 flex-1 rounded-lg border border-gray-300 px-2 py-1 text-xs"
          placeholder="Search mood/genre — e.g. calm piano documentary"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && search()}
        />
        <button
          onClick={search}
          disabled={searching}
          className="rounded-lg bg-slate-900 px-2.5 py-1 text-xs font-bold text-white transition hover:bg-slate-700 disabled:opacity-50"
        >
          {searching ? "Searching…" : "Search"}
        </button>
      </div>

      {tracks && tracks.length > 0 && (
        <div className="max-h-56 space-y-1 overflow-y-auto pr-1">
          {tracks.map((t) => (
            <div
              key={t.url}
              className="flex flex-wrap items-center gap-2 rounded-md border border-gray-200 bg-white px-2 py-1"
            >
              <div className="min-w-36 flex-1">
                <p className="truncate text-xs font-semibold text-slate-800" title={t.title}>{t.title}</p>
                <p className="truncate text-[11px] text-gray-400">
                  {t.creator || "Unknown artist"} · {t.license} · {fmtDuration(t.duration)}
                </p>
              </div>
              <audio controls preload="none" src={t.url} className="h-7 w-44" />
              <button
                onClick={() => use(t)}
                disabled={usingUrl === t.url}
                className="rounded-lg bg-gradient-to-r from-indigo-500 to-violet-500 px-2 py-1 text-xs font-bold text-white shadow-sm transition hover:opacity-90 disabled:opacity-50"
              >
                {usingUrl === t.url ? "Setting…" : "Use"}
              </button>
            </div>
          ))}
        </div>
      )}

      <div className="border-t border-indigo-100 pt-2">
        <p className="text-xs font-bold text-slate-800">
          ✨ Generate original track{" "}
          <span className="font-normal text-gray-400">(free, synthesized loop)</span>
        </p>
        <div className="mt-1.5 flex flex-wrap gap-1.5">
          <input
            className="min-w-36 flex-1 rounded-lg border border-gray-300 px-2 py-1 text-xs"
            placeholder="Mood — calm documentary, tense, uplifting, sad…"
            value={mood}
            onChange={(e) => setMood(e.target.value)}
          />
          <select
            className="rounded-lg border border-gray-300 px-1.5 py-1 text-xs"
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
            className="rounded-lg bg-gradient-to-r from-fuchsia-500 to-pink-500 px-2.5 py-1 text-xs font-bold text-white shadow-sm transition hover:opacity-90 disabled:opacity-50"
          >
            {generating ? "Composing…" : "✨ Generate"}
          </button>
        </div>
      </div>

      {doneMsg && <p className="text-xs font-semibold text-green-600">{doneMsg}</p>}
      {error && <p className="text-xs text-red-600">{error}</p>}
    </div>
  );
}
