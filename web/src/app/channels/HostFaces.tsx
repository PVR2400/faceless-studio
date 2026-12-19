"use client";

// The creator's photos for Facts-video thumbnails. A PNG with a transparent
// background (cut-out) gets a white sticker outline; a normal photo is shown
// in a bold ring. Shocked photos are used first.

import { useCallback, useEffect, useState } from "react";

const API = "/backend";

type Face = { id: string; mood: string; url: string; cutout: boolean };

const MOODS: [string, string][] = [
  ["shocked", "😱 Shocked"],
  ["pointing", "👉 Pointing"],
  ["smiling", "😄 Smiling"],
  ["thinking", "🤔 Thinking"],
];

const BTN =
  "rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-sm font-semibold text-slate-700 transition hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700 disabled:opacity-50";
const SEL =
  "rounded-lg border border-gray-300 bg-white px-2 py-1.5 text-sm focus:border-indigo-400 focus:outline-none focus:ring-2 focus:ring-indigo-100";
// Checkerboard so a cut-out's transparent background is visible.
const CHECKER = {
  backgroundImage:
    "linear-gradient(45deg,#e5e7eb 25%,transparent 25%),linear-gradient(-45deg,#e5e7eb 25%,transparent 25%),linear-gradient(45deg,transparent 75%,#e5e7eb 75%),linear-gradient(-45deg,transparent 75%,#e5e7eb 75%)",
  backgroundSize: "16px 16px",
  backgroundPosition: "0 0,0 8px,8px -8px,-8px 0",
};

const absUrl = (u: string) => (u.startsWith("http") ? u : `${API}${u}`);

export default function HostFaces({ channelId }: { channelId: number }) {
  const [faces, setFaces] = useState<Face[]>([]);
  const [mood, setMood] = useState("shocked");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    const res = await fetch(`${API}/channels/${channelId}/faces`);
    if (res.ok) setFaces((await res.json()).faces || []);
  }, [channelId]);
  useEffect(() => {
    load();
  }, [load]);

  const upload = async (file: File) => {
    setBusy(true);
    setError(null);
    try {
      const fd = new FormData();
      fd.append("mood", mood);
      fd.append("file", file);
      const res = await fetch(`${API}/channels/${channelId}/faces`, { method: "POST", body: fd });
      if (!res.ok) {
        const b = await res.json().catch(() => ({}));
        throw new Error(b?.detail || `Upload failed (${res.status})`);
      }
      setFaces((await res.json()).faces || []);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Upload failed");
    } finally {
      setBusy(false);
    }
  };

  const remove = async (f: Face) => {
    if (!confirm("Remove this photo? Thumbnails already made keep it.")) return;
    const res = await fetch(`${API}/channels/${channelId}/faces/${f.id}`, { method: "DELETE" });
    if (res.ok) setFaces((await res.json()).faces || []);
  };

  return (
    <div className="space-y-2">
      <p className="text-xs text-gray-500">
        Your face on every Facts thumbnail, next to the #1 fact&apos;s picture and big words. Upload 2–4 photos with
        big expressions — <b>😱 shocked</b> ones are used first. Best: a <b>PNG with the background removed</b> (it
        gets a white sticker edge). Free ways: Samsung Gallery → long-press yourself → <i>Save as image</i>; iPhone
        Photos → long-press yourself → <i>Copy</i>/<i>Share</i>; or remove.bg. A normal photo works too — it&apos;s
        shown in a bold yellow circle.
      </p>
      {faces.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {faces.map((f) => (
            <div key={f.id} className="w-28 space-y-1 rounded-lg border border-gray-200 p-1.5 text-center text-[11px]">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={absUrl(f.url)} alt={f.mood} className="h-28 w-full rounded object-contain" style={CHECKER} />
              <div className="font-semibold text-slate-700">{MOODS.find((m) => m[0] === f.mood)?.[1] || f.mood}</div>
              <div className={f.cutout ? "text-emerald-700" : "text-gray-500"}>
                {f.cutout ? "✓ cut-out" : "photo · in circle"}
              </div>
              <button type="button" onClick={() => remove(f)} className="text-red-600 hover:underline">
                Remove
              </button>
            </div>
          ))}
        </div>
      )}
      <div className="flex flex-wrap items-center gap-2">
        <select className={SEL} value={mood} onChange={(e) => setMood(e.target.value)}>
          {MOODS.map(([v, l]) => (
            <option key={v} value={v}>
              {l}
            </option>
          ))}
        </select>
        <label className={`${BTN} cursor-pointer`}>
          {busy ? "Uploading…" : "📸 Add photo (PNG / JPG)"}
          <input
            type="file"
            accept="image/png,image/jpeg,image/webp"
            className="hidden"
            disabled={busy}
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) upload(f);
              e.target.value = "";
            }}
          />
        </label>
      </div>
      {error && <p className="text-sm text-red-600">{error}</p>}
    </div>
  );
}
