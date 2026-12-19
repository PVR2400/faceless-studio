"use client";

// The creator's own recorded clips, placed into Facts videos:
// intro (start), engagement (between facts), subscribe outro (end).
// Telugu and English clips are kept apart so each version uses its own.

import { useCallback, useEffect, useState } from "react";

const API = "/backend";

export type HostClip = {
  id: string;
  slot: "intro" | "engage" | "outro";
  lang: "te" | "en";
  url: string;
  duration: number;
  text: string;
  label: string;
};

export const SLOT_INFO: Record<HostClip["slot"], { label: string; where: string; te: string; en: string }> = {
  intro: {
    label: "🎬 Intro",
    where: "Very start of the video (before the first fact)",
    te: "నమస్తే friends! Welcome back to మన channel. ఈ రోజు facts వింటే మీరు shock అవుతారు — చివరి వరకు చూడండి!",
    en: "Hey friends, welcome back! Today's facts will blow your mind — stay till number one!",
  },
  engage: {
    label: "💬 Engagement",
    where: "Between facts (after fact 2, then every 3rd fact)",
    te: "ఇంత వరకు facts ఎలా ఉన్నాయి? మీకు ఏది నచ్చిందో comment లో చెప్పండి — ఈ video ని మీ friend కి share చేయండి!",
    en: "Which fact surprised you so far? Tell me in the comments — and share this with a friend who doesn't know it!",
  },
  outro: {
    label: "🔔 Subscribe outro",
    where: "Very end of the video",
    te: "ఈ video నచ్చితే like చేయండి, channel ని subscribe చేసి bell icon నొక్కండి. Next video లో ఇంకా crazy facts తో కలుద్దాం. Bye!",
    en: "If you enjoyed this, hit like, subscribe and press the bell. See you in the next video with even crazier facts. Bye!",
  },
};

const LANG_LABEL: Record<HostClip["lang"], string> = { te: "తెలుగు Telugu-English", en: "🇬🇧 English" };

const BTN =
  "rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-sm font-semibold text-slate-700 transition hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700 disabled:opacity-50";
const BTN_PRIMARY =
  "rounded-lg bg-gradient-to-r from-indigo-500 to-violet-500 px-3 py-1.5 text-sm font-bold text-white shadow-sm transition hover:opacity-90 disabled:opacity-50";
const SEL =
  "rounded-lg border border-gray-300 bg-white px-2 py-1.5 text-sm focus:border-indigo-400 focus:outline-none focus:ring-2 focus:ring-indigo-100";

const absUrl = (u: string) => (u.startsWith("http") ? u : `${API}${u}`);

async function errText(res: Response, fallback: string) {
  try {
    const b = await res.json();
    if (b?.detail) return String(b.detail);
  } catch {}
  return fallback;
}

/** Fetch a channel's clips (used by New Video to show what will be placed). */
export async function fetchHostClips(channelId: number | string): Promise<HostClip[]> {
  const res = await fetch(`${API}/channels/${channelId}/clips`);
  if (!res.ok) return [];
  const d = await res.json();
  return Array.isArray(d?.clips) ? d.clips : [];
}

export default function HostClips({ channelId, channelLanguage }: { channelId: number; channelLanguage: string }) {
  const [clips, setClips] = useState<HostClip[]>([]);
  const [slot, setSlot] = useState<HostClip["slot"]>("intro");
  const [lang, setLang] = useState<HostClip["lang"]>(channelLanguage.startsWith("en") ? "en" : "te");
  const [text, setText] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tips, setTips] = useState(false);

  const load = useCallback(async () => setClips(await fetchHostClips(channelId)), [channelId]);
  useEffect(() => {
    load();
  }, [load]);

  const upload = async () => {
    if (!file) return setError("Choose the video file first.");
    setBusy(true);
    setError(null);
    try {
      const fd = new FormData();
      fd.append("slot", slot);
      fd.append("lang", lang);
      fd.append("text", text);
      fd.append("file", file);
      const res = await fetch(`${API}/channels/${channelId}/clips`, { method: "POST", body: fd });
      if (!res.ok) throw new Error(await errText(res, `Upload failed (${res.status})`));
      setClips((await res.json()).clips || []);
      setFile(null);
      setText("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Upload failed");
    } finally {
      setBusy(false);
    }
  };

  const remove = async (c: HostClip) => {
    if (!confirm(`Remove this ${SLOT_INFO[c.slot].label} clip? Videos already made with it keep it.`)) return;
    const res = await fetch(`${API}/channels/${channelId}/clips/${c.id}`, { method: "DELETE" });
    if (res.ok) setClips((await res.json()).clips || []);
    else setError(await errText(res, "Could not remove the clip"));
  };

  const count = (l: HostClip["lang"], s: HostClip["slot"]) => clips.filter((c) => c.lang === l && c.slot === s).length;

  return (
    <div className="space-y-3">
      <p className="text-xs text-gray-500">
        Record yourself once on your phone (5–30 s each, face the camera, good light, quiet room). Facts videos place
        them automatically: <b>intro</b> at the start, <b>engagement</b> clips between facts (a different order every
        video), <b>outro</b> at the end — replacing the robot-voice subscribe lines. Telugu and English clips stay
        separate.{" "}
        <button type="button" onClick={() => setTips((t) => !t)} className="font-semibold text-indigo-600 hover:underline">
          {tips ? "Hide" : "What should I say?"}
        </button>
      </p>
      {tips && (
        <div className="space-y-2 rounded-lg bg-indigo-50 p-2.5 text-xs text-slate-700">
          {(Object.keys(SLOT_INFO) as HostClip["slot"][]).map((s) => (
            <div key={s}>
              <b>{SLOT_INFO[s].label}</b> — {SLOT_INFO[s].where}
              <div className="mt-0.5">తెలుగు: “{SLOT_INFO[s].te}”</div>
              <div>English: “{SLOT_INFO[s].en}”</div>
            </div>
          ))}
          <div>
            💡 Record 2–4 different <b>engagement</b> clips so videos don&apos;t repeat. Keep intro/outro free of a
            specific topic, so one clip works for every video.
          </div>
        </div>
      )}

      <div className="grid gap-2 sm:grid-cols-2">
        {(["te", "en"] as const).map((l) => (
          <div key={l} className="rounded-lg border border-gray-100 p-2 text-xs">
            <div className="mb-1 font-bold text-slate-700">{LANG_LABEL[l]}</div>
            <div className="flex flex-wrap gap-1.5">
              {(Object.keys(SLOT_INFO) as HostClip["slot"][]).map((s) => (
                <span
                  key={s}
                  className={`rounded-full px-2 py-0.5 font-semibold ${
                    count(l, s) ? "bg-emerald-50 text-emerald-700" : "bg-gray-100 text-gray-500"
                  }`}
                >
                  {SLOT_INFO[s].label} {count(l, s) ? `✓${count(l, s) > 1 ? ` ×${count(l, s)}` : ""}` : "—"}
                </span>
              ))}
            </div>
          </div>
        ))}
      </div>

      {clips.length > 0 && (
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {clips.map((c) => (
            <div key={c.id} className="space-y-1 rounded-lg border border-gray-200 p-2">
              <video src={absUrl(c.url)} controls preload="metadata" className="aspect-video w-full rounded bg-black" />
              <div className="flex items-center justify-between gap-2 text-xs">
                <span className="font-bold text-slate-700">
                  {SLOT_INFO[c.slot].label} · {c.lang === "te" ? "తెలుగు" : "English"} · {Math.round(c.duration)}s
                </span>
                <button type="button" onClick={() => remove(c)} className="text-red-600 hover:underline">
                  Remove
                </button>
              </div>
              {c.text && <p className="line-clamp-2 text-xs text-gray-500">“{c.text}”</p>}
            </div>
          ))}
        </div>
      )}

      <div className="space-y-2 rounded-lg border border-dashed border-indigo-200 p-2.5">
        <div className="flex flex-wrap items-center gap-2">
          <select className={SEL} value={slot} onChange={(e) => setSlot(e.target.value as HostClip["slot"])}>
            {(Object.keys(SLOT_INFO) as HostClip["slot"][]).map((s) => (
              <option key={s} value={s}>
                {SLOT_INFO[s].label}
              </option>
            ))}
          </select>
          <select className={SEL} value={lang} onChange={(e) => setLang(e.target.value as HostClip["lang"])}>
            <option value="te">{LANG_LABEL.te}</option>
            <option value="en">{LANG_LABEL.en}</option>
          </select>
          <label className={`${BTN} cursor-pointer`}>
            🎥 {file ? file.name.slice(0, 28) : "Choose video (MP4 / MOV)"}
            <input
              type="file"
              accept="video/mp4,video/quicktime,video/webm,.mp4,.mov,.m4v,.webm"
              className="hidden"
              onChange={(e) => {
                setFile(e.target.files?.[0] || null);
                e.target.value = "";
              }}
            />
          </label>
          <button type="button" onClick={upload} disabled={busy || !file} className={BTN_PRIMARY}>
            {busy ? "Uploading…" : "⬆ Add clip"}
          </button>
        </div>
        <input
          className="w-full rounded-lg border border-gray-300 px-2.5 py-1.5 text-sm"
          placeholder={`What you say in it (optional — used for subtitles), e.g. ${SLOT_INFO[slot][lang]}`}
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        {error && <p className="text-sm text-red-600">{error}</p>}
      </div>
    </div>
  );
}
