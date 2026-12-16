"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Button, Input } from "../../components/ui";
import MusicPicker from "../../components/MusicPicker";
import OverlayPlaylistEditor, {
  legacyToItems,
  type OverlayItem,
} from "../../components/OverlayPlaylistEditor";
import {
  PACE_PRESETS,
  TTS_MODELS,
  voiceLabel,
  voicesForModel,
  type VoiceOption,
} from "../../lib/voices";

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
  strip_watermark_pct?: number | null;
  overlay_type?: string | null;
  overlay_text?: string | null;
  overlay_image_url?: string | null;
  overlay_position?: string | null;
  overlay_playlist?: string | null;
  intro_text?: string | null;
  subscribe_mid_text?: string | null;
  subscribe_end_text?: string | null;
  style_transcript?: string | null;
  style_image_url?: string | null;
  style_image_desc?: string | null;
  visual_style_prompt?: string | null;
  visual_segment_seconds?: number | null;
  style_prompt: string;
  created_at?: string | null;
};

const absUrl = (u?: string | null) =>
  !u ? undefined : u.startsWith("http") ? u : `${API}${u}`;

type ProfileDraft = {
  name: string;
  language: string;
  tts_provider: string;
  style_prompt: string;
};

const selectClass = "w-full rounded-md border border-gray-300 p-2";

const AVATAR_GRADIENTS = [
  "from-indigo-500 to-violet-500",
  "from-fuchsia-500 to-pink-500",
  "from-cyan-500 to-blue-500",
  "from-amber-500 to-orange-500",
  "from-emerald-500 to-teal-500",
];

function VoiceSelect({
  model,
  value,
  onChange,
}: {
  model: string;
  value: string;
  onChange: (v: string) => void;
}) {
  const voices = voicesForModel(model);
  const known = voices.some((v) => v.id === value);
  return (
    <select className={selectClass} value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">Default voice for model</option>
      {!known && value && <option value={value}>{value} (current)</option>}
      {(["Female", "Male"] as const).map((g) => (
        <optgroup key={g} label={g}>
          {voices
            .filter((v) => v.gender === g)
            .map((v: VoiceOption) => (
              <option key={v.id} value={v.id}>
                {v.label}
                {v.recommended ? " ★" : ""}
                {v.tag ? ` — ${v.tag}` : ""}
              </option>
            ))}
        </optgroup>
      ))}
    </select>
  );
}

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

const CHANNEL_GRADIENTS = [
  "from-indigo-500 to-violet-500",
  "from-fuchsia-500 to-pink-500",
  "from-cyan-500 to-blue-500",
  "from-amber-500 to-orange-500",
  "from-emerald-500 to-teal-500",
];

export default function ChannelsPage() {
  const [channels, setChannels] = useState<Channel[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Per-card voice drafts
  const [voiceDrafts, setVoiceDrafts] = useState<Record<number, string>>({});
  const [modelDrafts, setModelDrafts] = useState<Record<number, string>>({});
  const [paceDrafts, setPaceDrafts] = useState<Record<number, number>>({});
  const [previewingKey, setPreviewingKey] = useState<string | null>(null);
  const [wmDrafts, setWmDrafts] = useState<
    Record<number, { text: string; type: string; strip: string }>
  >({});
  const [transcriptDrafts, setTranscriptDrafts] = useState<Record<number, string>>({});
  const [visualStyleDrafts, setVisualStyleDrafts] = useState<Record<number, string>>({});
  const [visualSegDrafts, setVisualSegDrafts] = useState<Record<number, number>>({});
  const [ytUrlDrafts, setYtUrlDrafts] = useState<Record<number, string>>({});
  const [musicQueryDrafts, setMusicQueryDrafts] = useState<Record<number, string>>({});
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [pickerOpenFor, setPickerOpenFor] = useState<number | null>(null);

  const useMusicUrl = async (ch: Channel, url: string) => {
    const res = await fetch(`${API}/channels/${ch.id}/fetch-music`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url }),
    });
    if (!res.ok) {
      const b = await res.json().catch(() => ({}));
      throw new Error(b?.detail || `Use track failed (${res.status})`);
    }
    await load();
  };

  const generateMusic = async (ch: Channel, mood: string, seconds: number) => {
    const res = await fetch(`${API}/channels/${ch.id}/generate-music`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query: mood, seconds }),
    });
    if (!res.ok) {
      const b = await res.json().catch(() => ({}));
      throw new Error(b?.detail || `Generation failed (${res.status})`);
    }
    await load();
  };
  const [editingId, setEditingId] = useState<number | null>(null);
  const [profileDrafts, setProfileDrafts] = useState<Record<number, ProfileDraft>>({});

  const load = useCallback(async () => {
    try {
      const res = await fetch(`${API}/channels`);
      if (!res.ok) throw new Error(`API error ${res.status}`);
      setChannels(await res.json());
      setError(null);
    } catch (e) {
      setError(
        `API unreachable at ${API} — ${
          e instanceof Error ? e.message : "network error"
        }`
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const cardModel = (ch: Channel) => modelDrafts[ch.id] ?? ch.tts_model ?? "bulbul:v3";
  const cardVoice = (ch: Channel) => voiceDrafts[ch.id] ?? ch.voice_id ?? "";
  const cardPace = (ch: Channel) => paceDrafts[ch.id] ?? ch.tts_pace ?? 1.0;

  const saveVoice = async (ch: Channel) => {
    setError(null);
    const res = await fetch(`${API}/channels/${ch.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        voice_id: cardVoice(ch) || null,
        tts_model: cardModel(ch),
        tts_pace: cardPace(ch),
      }),
    });
    if (res.ok) {
      await load();
    } else {
      setError(`Save failed (${res.status})`);
    }
  };

  const startEdit = (ch: Channel) => {
    setProfileDrafts((prev) => ({
      ...prev,
      [ch.id]: {
        name: ch.name,
        language: ch.language,
        tts_provider: ch.tts_provider,
        style_prompt: ch.style_prompt || "",
      },
    }));
    setEditingId(ch.id);
  };

  const saveProfile = async (ch: Channel) => {
    const d = profileDrafts[ch.id];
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

  const uploadChannelMusic = async (ch: Channel, file: File) => {
    setError(null);
    const fd = new FormData();
    fd.append("file", file);
    const res = await fetch(`${API}/channels/${ch.id}/music`, {
      method: "POST",
      body: fd,
    });
    if (res.ok) await load();
    else setError(`Music upload failed (${res.status})`);
  };

  const removeChannelMusic = async (ch: Channel) => {
    const res = await fetch(`${API}/channels/${ch.id}/music`, {
      method: "DELETE",
    });
    if (res.ok) await load();
    else setError(`Remove failed (${res.status})`);
  };

  const wmOf = (ch: Channel) =>
    wmDrafts[ch.id] ?? {
      text: ch.watermark_text || "",
      type: ch.watermark_type || "",
      strip: ch.strip_watermark_pct ? String(ch.strip_watermark_pct) : "",
    };

  const [ctaDrafts, setCtaDrafts] = useState<
    Record<number, { intro: string; mid: string; end: string }>
  >({});

  const ctaOf = (ch: Channel) =>
    ctaDrafts[ch.id] ?? {
      intro: ch.intro_text || "",
      mid: ch.subscribe_mid_text || "",
      end: ch.subscribe_end_text || "",
    };

  const saveCta = async (ch: Channel) => {
    const c = ctaOf(ch);
    setError(null);
    const res = await fetch(`${API}/channels/${ch.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        intro_text: c.intro.trim() || null,
        subscribe_mid_text: c.mid.trim() || null,
        subscribe_end_text: c.end.trim() || null,
      }),
    });
    if (res.ok) await load();
    else setError(`Save failed (${res.status})`);
  };

  const generateCta = async (ch: Channel) => {
    setError(null);
    setBusyKey(`cta-${ch.id}`);
    try {
      const res = await fetch(`${API}/channels/${ch.id}/generate-cta`, { method: "POST" });
      if (!res.ok) {
        const b = await res.json().catch(() => ({}));
        throw new Error(b?.detail || `Generate failed (${res.status})`);
      }
      const d = await res.json();
      setCtaDrafts((prev) => ({
        ...prev,
        [ch.id]: {
          intro: d.intro_text || "",
          mid: d.subscribe_mid_text || "",
          end: d.subscribe_end_text || "",
        },
      }));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Generate failed");
    } finally {
      setBusyKey(null);
    }
  };

  const [ovDrafts, setOvDrafts] = useState<
    Record<number, { type: string; text: string; pos: string }>
  >({});

  const ovOf = (ch: Channel) =>
    ovDrafts[ch.id] ?? {
      type: ch.overlay_type || "",
      text: ch.overlay_text || "",
      pos: ch.overlay_position || "bottom-right",
    };

  const saveOverlay = async (ch: Channel) => {
    const o = ovOf(ch);
    setError(null);
    const res = await fetch(`${API}/channels/${ch.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        overlay_type: o.type || null,
        overlay_text: o.text.trim() || null,
        overlay_position: o.pos,
      }),
    });
    if (res.ok) await load();
    else setError(`Overlay save failed (${res.status})`);
  };

  const uploadChannelOverlay = async (ch: Channel, file: File): Promise<string> => {
    const fd = new FormData();
    fd.append("file", file);
    const res = await fetch(`${API}/channels/${ch.id}/overlay-image`, {
      method: "POST",
      body: fd,
    });
    if (!res.ok) throw new Error(`Upload failed (${res.status})`);
    const updated = await res.json();
    await load();
    return updated.overlay_image_url || "";
  };

  const removeChannelOverlay = async (ch: Channel) => {
    const res = await fetch(`${API}/channels/${ch.id}/overlay-image`, {
      method: "DELETE",
    });
    if (res.ok) await load();
    else setError(`Remove failed (${res.status})`);
  };

  const [plDrafts, setPlDrafts] = useState<Record<number, OverlayItem[]>>({});
  const plOf = (ch: Channel): OverlayItem[] => plDrafts[ch.id] ?? legacyToItems(ch);

  const saveOverlayPlaylist = async (ch: Channel) => {
    setError(null);
    const res = await fetch(`${API}/channels/${ch.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ overlay_playlist: JSON.stringify(plOf(ch)) }),
    });
    if (res.ok) await load();
    else setError(`Overlay save failed (${res.status})`);
  };

  const saveWatermark = async (ch: Channel) => {
    const wm = wmOf(ch);
    setError(null);
    const res = await fetch(`${API}/channels/${ch.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        watermark_text: wm.text.trim() || null,
        watermark_type: wm.type || null,
        strip_watermark_pct: wm.strip === "" ? null : Number(wm.strip),
      }),
    });
    if (res.ok) await load();
    else setError(`Watermark save failed (${res.status})`);
  };

  const fetchChannelMusic = async (ch: Channel) => {
    setError(null);
    setBusyKey(`music-${ch.id}`);
    try {
      const res = await fetch(`${API}/channels/${ch.id}/fetch-music`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query: musicQueryDrafts[ch.id] || undefined }),
      });
      if (!res.ok) {
        const b = await res.json().catch(() => ({}));
        throw new Error(b?.detail || `Fetch failed (${res.status})`);
      }
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Music fetch failed");
    } finally {
      setBusyKey(null);
    }
  };

  const uploadStyleImage = async (ch: Channel, file: File) => {
    setError(null);
    setBusyKey(`styleimg-${ch.id}`);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const res = await fetch(`${API}/channels/${ch.id}/style-image`, {
        method: "POST",
        body: fd,
      });
      if (!res.ok) throw new Error(`Upload failed (${res.status})`);
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Upload failed");
    } finally {
      setBusyKey(null);
    }
  };

  const removeStyleImage = async (ch: Channel) => {
    const res = await fetch(`${API}/channels/${ch.id}/style-image`, {
      method: "DELETE",
    });
    if (res.ok) await load();
    else setError(`Remove failed (${res.status})`);
  };

  const saveTranscript = async (ch: Channel) => {
    setError(null);
    const res = await fetch(`${API}/channels/${ch.id}/style-transcript`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        transcript: transcriptDrafts[ch.id] ?? ch.style_transcript ?? "",
      }),
    });
    if (res.ok) await load();
    else setError(`Save failed (${res.status})`);
  };

  const saveVisualStyle = async (ch: Channel) => {
    setError(null);
    const value = (visualStyleDrafts[ch.id] ?? ch.visual_style_prompt ?? "").trim();
    const res = await fetch(`${API}/channels/${ch.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        visual_style_prompt: value || null,
        visual_segment_seconds:
          visualSegDrafts[ch.id] ?? ch.visual_segment_seconds ?? 5,
      }),
    });
    if (res.ok) await load();
    else setError(`Save failed (${res.status})`);
  };

  const fetchTranscriptFromUrl = async (ch: Channel) => {
    setError(null);
    setBusyKey(`yt-${ch.id}`);
    try {
      const res = await fetch(`${API}/channels/${ch.id}/style-transcript-url`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url: ytUrlDrafts[ch.id] || "" }),
      });
      if (!res.ok) {
        const b = await res.json().catch(() => ({}));
        throw new Error(b?.detail || `Fetch failed (${res.status})`);
      }
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Transcript fetch failed");
    } finally {
      setBusyKey(null);
    }
  };

  const removeTranscript = async (ch: Channel) => {
    const res = await fetch(`${API}/channels/${ch.id}/style-transcript`, {
      method: "DELETE",
    });
    if (res.ok) {
      setTranscriptDrafts((prev) => ({ ...prev, [ch.id]: "" }));
      await load();
    } else setError(`Remove failed (${res.status})`);
  };

  const previewVoice = async (
    key: string,
    opts: { voice_id: string; tts_model: string; tts_pace: number; language: string }
  ) => {
    setError(null);
    setPreviewingKey(key);
    try {
      const res = await fetch(`${API}/channels/voice-preview`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          voice_id: opts.voice_id || null,
          tts_model: opts.tts_model,
          tts_pace: opts.tts_pace,
          language: opts.language,
        }),
      });
      if (!res.ok) {
        const b = await res.json().catch(() => ({}));
        throw new Error(b?.detail || `Preview failed (${res.status})`);
      }
      const data = await res.json();
      const audio = new Audio(
        `data:${data.content_type || "audio/wav"};base64,${data.audio_base64}`
      );
      await audio.play();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Preview failed");
    } finally {
      setPreviewingKey(null);
    }
  };


  return (
    <div className="mx-auto w-full max-w-[1400px] p-6">
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-slate-900">
            Your Channels
          </h1>
          <p className="text-sm text-gray-500">
            {channels.length} channel{channels.length === 1 ? "" : "s"} · click Edit to modify voice, music, watermark & style
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link
            href="/channels/clone"
            className="rounded-xl border px-4 py-2.5 text-sm font-bold text-slate-700 transition hover:bg-gray-50"
          >
            🔗 Clone from YouTube
          </Link>
          <Link
            href="/channels/new"
            className="rounded-xl bg-gradient-to-r from-indigo-500 to-violet-500 px-5 py-2.5 text-sm font-bold text-white shadow-lg shadow-indigo-500/25 transition hover:opacity-90"
          >
            ➕ Create New Channel
          </Link>
        </div>
      </div>
      {error && (
        <p className="mb-4 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600">{error}</p>
      )}


      {loading ? (
        <p>Loading…</p>
      ) : channels.length === 0 ? (
        <div className="rounded-3xl border border-dashed border-gray-300 bg-white/60 p-10 text-center">
          <p className="text-4xl">📺</p>
          <p className="mt-3 font-bold text-slate-800">No channels yet</p>
          <p className="mt-1 text-sm text-gray-500">Create your first channel to start publishing faceless videos.</p>
          <Link href="/channels/new" className="mt-5 inline-block rounded-xl bg-gradient-to-r from-indigo-500 to-violet-500 px-5 py-2.5 text-sm font-bold text-white shadow-lg shadow-indigo-500/25 transition hover:opacity-90">
            ➕ Create New Channel
          </Link>
        </div>
      ) : (
        <div className="overflow-x-auto rounded-2xl border border-gray-100 bg-white shadow-sm">
          <div className="grid min-w-[900px] grid-cols-[3rem_7rem_minmax(220px,1.7fr)_auto_auto_auto_auto_auto] items-center gap-3 border-b bg-slate-50 px-5 py-3 text-[11px] font-bold uppercase tracking-wider text-gray-400">
            <span>S.No</span>
            <span>Date</span>
            <span>Channel Name</span>
            <span>Voice</span>
            <span>Model · Pace</span>
            <span>Music</span>
            <span>Watermark</span>
            <span className="text-right">Actions</span>
          </div>
          {channels.map((ch, i) => (
            <div key={ch.id} className="border-b border-gray-50 last:border-b-0">
              <div className="grid min-w-[900px] grid-cols-[3rem_7rem_minmax(220px,1.7fr)_auto_auto_auto_auto_auto] items-center gap-3 px-5 py-3.5 transition hover:bg-indigo-50/40">
                <span className="font-semibold text-slate-400">{i + 1}</span>
                <span className="whitespace-nowrap text-sm text-gray-500">{fmtDate(ch.created_at)}</span>
                <div className="flex min-w-0 items-center gap-3">
                  <div className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-gradient-to-br text-base font-extrabold text-white shadow-md ${CHANNEL_GRADIENTS[i % CHANNEL_GRADIENTS.length]}`}>
                    {ch.name.trim().charAt(0).toUpperCase() || "?"}
                  </div>
                  <div className="min-w-0">
                    <h3 className="truncate text-base font-extrabold leading-tight tracking-tight text-slate-900" title={ch.name}>
                      {ch.name}
                    </h3>
                    <p className="truncate text-xs text-gray-400">
                      {ch.language} · {ch.tts_provider}
                    </p>
                  </div>
                </div>
                <span className="w-fit whitespace-nowrap rounded-full bg-indigo-50 px-2.5 py-1 text-xs font-semibold text-indigo-700">
                  🎙 {voiceLabel(ch.tts_model || "bulbul:v3", ch.voice_id)}
                </span>
                <span className="w-fit whitespace-nowrap rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-600">
                  {ch.tts_model || "bulbul:v3"} · {ch.tts_pace || 1.0}×
                </span>
                <span className={`w-fit whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-semibold ${ch.music_url ? "bg-fuchsia-50 text-fuchsia-700" : "bg-gray-50 text-gray-400"}`}>
                  🎵 {ch.music_url ? "Music set" : "No music"}
                </span>
                <span className="w-fit whitespace-nowrap rounded-full bg-cyan-50 px-2.5 py-1 text-xs font-semibold text-cyan-700">
                  💧 {ch.watermark_text ? `${ch.watermark_text} (${ch.watermark_type || "static"})` : "—"}
                </span>
                <span className="flex shrink-0 items-center gap-2 justify-self-end">
                  <button
                    onClick={() =>
                      editingId === ch.id ? setEditingId(null) : startEdit(ch)
                    }
                    className="rounded-lg border px-2.5 py-1 text-xs font-bold text-slate-600 transition hover:bg-slate-900 hover:text-white"
                  >
                    {editingId === ch.id ? "Close" : "✏️ Edit"}
                  </button>
                  <Link
                    href={`/videos?channel_id=${ch.id}`}
                    className="rounded-lg border border-indigo-200 bg-indigo-50 px-2.5 py-1 text-xs font-bold text-indigo-700 transition hover:bg-indigo-100"
                  >
                    🎬 Videos
                  </Link>
                  <Link
                    href={`/videos/new?channel_id=${ch.id}`}
                    className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-bold text-white transition hover:bg-slate-700"
                  >
                    + New video
                  </Link>
                </span>
              </div>
              {editingId === ch.id && (
                <div className="space-y-3 border-t border-gray-100 bg-slate-50/70 px-5 py-4">
              {profileDrafts[ch.id] && (
                <div className="mt-3 space-y-2 rounded-md border bg-gray-50 p-3">
                  <Input
                    value={profileDrafts[ch.id].name}
                    onChange={(e) =>
                      setProfileDrafts((prev) => ({
                        ...prev,
                        [ch.id]: { ...prev[ch.id], name: e.target.value },
                      }))
                    }
                    placeholder="Channel name"
                  />
                  <div className="flex flex-wrap gap-2">
                    <select
                      className="rounded-md border border-gray-300 p-2"
                      value={profileDrafts[ch.id].language}
                      onChange={(e) =>
                        setProfileDrafts((prev) => ({
                          ...prev,
                          [ch.id]: { ...prev[ch.id], language: e.target.value },
                        }))
                      }
                    >
                      <option value="te-IN">Telugu (te-IN)</option>
                      <option value="en-IN">English — India (en-IN)</option>
                      <option value="en-US">English — US (en-US)</option>
                    </select>
                    <select
                      className="rounded-md border border-gray-300 p-2"
                      value={profileDrafts[ch.id].tts_provider}
                      onChange={(e) =>
                        setProfileDrafts((prev) => ({
                          ...prev,
                          [ch.id]: { ...prev[ch.id], tts_provider: e.target.value },
                        }))
                      }
                    >
                      <option value="sarvam">Sarvam</option>
                      <option value="elevenlabs">ElevenLabs (later)</option>
                    </select>
                  </div>
                  <textarea
                    className="w-full rounded-md border border-gray-300 p-2"
                    rows={3}
                    value={profileDrafts[ch.id].style_prompt}
                    onChange={(e) =>
                      setProfileDrafts((prev) => ({
                        ...prev,
                        [ch.id]: { ...prev[ch.id], style_prompt: e.target.value },
                      }))
                    }
                    placeholder="Style prompt — tone, audience, format rules…"
                  />
                  <button
                    onClick={() => saveProfile(ch)}
                    className="rounded-md bg-blue-600 px-3 py-1 text-sm text-white hover:bg-blue-700"
                  >
                    Save profile
                  </button>
                </div>
              )}
              <p className="mt-1 text-sm text-gray-500">
                Voice: {voiceLabel(ch.tts_model || "bulbul:v3", ch.voice_id)} ·{" "}
                {ch.tts_model || "bulbul:v3"} · pace {ch.tts_pace || 1.0}×
              </p>
              {ch.style_prompt && (
                <p className="mt-1 text-sm text-gray-500">{ch.style_prompt}</p>
              )}
              <div className="mt-3 rounded-md border bg-gray-50 p-3">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-sm font-medium">🎵 Background music:</span>
                  {ch.music_url ? (
                    <audio controls src={absUrl(ch.music_url)} className="h-8 max-w-xs" />
                  ) : (
                    <span className="text-sm text-gray-500">
                      none (videos generated voice-only)
                    </span>
                  )}
                  <label className="cursor-pointer rounded-md border px-3 py-1 text-sm hover:bg-gray-100">
                    {ch.music_url ? "Replace" : "Upload"}
                    <input
                      type="file"
                      accept="audio/*"
                      className="hidden"
                      onChange={(e) => {
                        const f = e.target.files?.[0];
                        if (f) uploadChannelMusic(ch, f);
                        e.target.value = "";
                      }}
                    />
                  </label>
                  {ch.music_url && (
                    <button
                      onClick={() => removeChannelMusic(ch)}
                      className="rounded-md border border-red-300 px-3 py-1 text-sm text-red-600 hover:bg-red-50"
                    >
                      Remove
                    </button>
                  )}
                </div>
                <p className="mt-1 text-xs text-gray-400">
                  Looped + ducked under narration in every generated video of this channel.
                  One short tune is enough — it repeats automatically.
                </p>
              </div>
              <div className="mt-2 flex flex-wrap items-center gap-2">
                <input
                  className="min-w-48 flex-1 rounded-lg border border-gray-300 p-2 text-sm"
                  placeholder="🎵 Mood for music fetch — e.g. calm documentary piano"
                  value={musicQueryDrafts[ch.id] || ""}
                  onChange={(e) =>
                    setMusicQueryDrafts((prev) => ({ ...prev, [ch.id]: e.target.value }))
                  }
                />
                <button
                  onClick={() => fetchChannelMusic(ch)}
                  disabled={busyKey === `music-${ch.id}`}
                  className="rounded-md border px-3 py-1.5 text-sm hover:bg-gray-100 disabled:opacity-50"
                >
                  {busyKey === `music-${ch.id}` ? "Fetching…" : "Fetch music track"}
                </button>
                <button
                  onClick={() =>
                    setPickerOpenFor((prev) => (prev === ch.id ? null : ch.id))
                  }
                  className="rounded-md border border-indigo-200 bg-indigo-50 px-3 py-1.5 text-sm font-bold text-indigo-700 hover:bg-indigo-100"
                >
                  {pickerOpenFor === ch.id ? "Close music library" : "🎵 Browse free tracks / Generate"}
                </button>
              </div>
              {pickerOpenFor === ch.id && (
                <MusicPicker
                  onUseUrl={(url) => useMusicUrl(ch, url)}
                  onGenerate={(mood, secs) => generateMusic(ch, mood, secs)}
                />
              )}

              <div className="mt-3 rounded-md border bg-gray-50 p-3">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-sm font-medium">💧 Watermark:</span>
                  <input
                    className="min-w-40 flex-1 rounded-lg border border-gray-300 p-2 text-sm"
                    placeholder="@YourChannel"
                    value={wmOf(ch).text}
                    onChange={(e) =>
                      setWmDrafts((prev) => ({
                        ...prev,
                        [ch.id]: { ...wmOf(ch), text: e.target.value },
                      }))
                    }
                  />
                  <select
                    className="rounded-lg border border-gray-300 p-2 text-sm"
                    value={wmOf(ch).type}
                    onChange={(e) =>
                      setWmDrafts((prev) => ({
                        ...prev,
                        [ch.id]: { ...wmOf(ch), type: e.target.value },
                      }))
                    }
                  >
                    <option value="">Off</option>
                    <option value="static">Static (fixed)</option>
                    <option value="motion">Motion (drifting)</option>
                  </select>
                  <select
                    className="rounded-lg border border-gray-300 p-2 text-sm"
                    value={wmOf(ch).strip}
                    onChange={(e) =>
                      setWmDrafts((prev) => ({
                        ...prev,
                        [ch.id]: { ...wmOf(ch), strip: e.target.value },
                      }))
                    }
                    title="Crop this much off the bottom of every visual when generating to strip provider watermarks"
                  >
                    <option value="">No stripping</option>
                    <option value="0.08">Strip bottom 8%</option>
                    <option value="0.12">Strip bottom 12%</option>
                    <option value="0.15">Strip bottom 15%</option>
                  </select>
                  <button
                    onClick={() => saveWatermark(ch)}
                    className="rounded-md border px-3 py-1.5 text-sm hover:bg-gray-100"
                  >
                    Save watermark
                  </button>
                </div>
                <p className="mt-1 text-xs text-gray-400">
                  White bold text at the bottom of every generated video — recognizable, hard to crop out.
                  Pick ONE style: fixed, or drifting along the bottom edge.
                  Stripping crops the bottom of source visuals when generating (removes provider watermarks there).
                </p>
              </div>

              <div className="mt-3 space-y-2 rounded-md border bg-gray-50 p-3">
                <p className="text-sm font-medium">
                  🎬 Intro & subscribe notes{" "}
                  <span className="font-normal text-gray-400">
                    (spoken verbatim in every video: start · middle · end)
                  </span>
                </p>
                {(
                  [
                    ["intro", "Introduction (video start)"],
                    ["mid", "Subscribe reminder (middle)"],
                    ["end", "Subscribe note (end)"],
                  ] as const
                ).map(([key, label]) => (
                  <div key={key}>
                    <label className="mb-1 block text-xs font-semibold text-gray-500">
                      {label}
                    </label>
                    <textarea
                      className="w-full rounded-lg border border-gray-300 p-2 text-sm"
                      rows={2}
                      placeholder={
                        key === "intro"
                          ? "e.g. నమస్కారం, మీరు చూస్తున్నారు StoryTelling…"
                          : key === "mid"
                            ? "e.g. ఇలాంటి మరిన్ని కథలు కావాలంటే Subscribe చేయండి…"
                            : "e.g. మళ్ళీ కలుద్దాం తదుపరి వీడియోలో. జై హింద్!"
                      }
                      value={ctaOf(ch)[key]}
                      onChange={(e) =>
                        setCtaDrafts((prev) => ({
                          ...prev,
                          [ch.id]: { ...ctaOf(ch), [key]: e.target.value },
                        }))
                      }
                    />
                  </div>
                ))}
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    onClick={() => generateCta(ch)}
                    disabled={busyKey === `cta-${ch.id}`}
                    title="Draft intro + subscribe lines with Claude AI from this channel's name/style — review them here, then Save"
                    className="rounded-md border border-indigo-300 bg-indigo-50 px-3 py-1.5 text-sm font-semibold text-indigo-700 hover:bg-indigo-100 disabled:opacity-50"
                  >
                    {busyKey === `cta-${ch.id}` ? "Generating with AI…" : "✨ Generate with AI"}
                  </button>
                  <button
                    onClick={() => saveCta(ch)}
                    className="rounded-md border px-3 py-1.5 text-sm hover:bg-gray-100"
                  >
                    Save intro/subscribe notes
                  </button>
                  <span className="text-xs text-gray-400">
                    Auto-added to every new video on this channel (Automated + Manual).
                  </span>
                </div>
              </div>

              <div className="mt-3 space-y-2 rounded-md border bg-gray-50 p-3">
                <p className="text-sm font-medium">
                  📢 On-screen ads{" "}
                  <span className="font-normal text-gray-400">
                    (default rotation for renders — each ad plays its slot, then loops)
                  </span>
                </p>
                <OverlayPlaylistEditor
                  items={plOf(ch)}
                  onChange={(items) =>
                    setPlDrafts((prev) => ({ ...prev, [ch.id]: items }))
                  }
                  onUploadImage={(file) => uploadChannelOverlay(ch, file)}
                />
                <button
                  onClick={() => saveOverlayPlaylist(ch)}
                  className="rounded-md border px-3 py-1.5 text-sm hover:bg-gray-100"
                >
                  Save overlay playlist
                </button>
              </div>

              <div className="mt-3 space-y-3 rounded-md border bg-gray-50 p-3">
                <p className="text-sm font-medium">
                  🎨 Style reference{" "}
                  <span className="font-normal text-gray-400">
                    (new scripts will match this look — for generated images, set the Visual style lock below)
                  </span>
                </p>
                <div className="flex flex-wrap items-center gap-2">
                  {ch.style_image_url && (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img
                      src={absUrl(ch.style_image_url)}
                      alt="Style reference"
                      className="h-20 rounded-lg object-cover"
                    />
                  )}
                  {ch.style_image_desc && (
                    <p className="max-w-md text-xs text-gray-500">{ch.style_image_desc}</p>
                  )}
                  <label className="cursor-pointer rounded-md border px-3 py-1 text-sm hover:bg-gray-100">
                    {busyKey === `styleimg-${ch.id}`
                      ? "Analyzing…"
                      : ch.style_image_url
                        ? "Replace style image"
                        : "Upload style image"}
                    <input
                      type="file"
                      accept="image/*"
                      className="hidden"
                      onChange={(e) => {
                        const f = e.target.files?.[0];
                        if (f) uploadStyleImage(ch, f);
                        e.target.value = "";
                      }}
                    />
                  </label>
                  {ch.style_image_url && (
                    <button
                      onClick={() => removeStyleImage(ch)}
                      className="rounded-md border border-red-300 px-3 py-1 text-sm text-red-600 hover:bg-red-50"
                    >
                      Remove
                    </button>
                  )}
                </div>
                <textarea
                  className="w-full rounded-lg border border-gray-300 p-2 text-sm"
                  rows={4}
                  placeholder="Paste a reference video's transcript here (YouTube → ⋯ → Open transcript → copy) — structure, pacing and hook style will be matched, content will not be copied."
                  value={transcriptDrafts[ch.id] ?? ch.style_transcript ?? ""}
                  onChange={(e) =>
                    setTranscriptDrafts((prev) => ({ ...prev, [ch.id]: e.target.value }))
                  }
                />
                <p className="text-sm font-medium">
                  🎬 Visual style lock{" "}
                  <span className="font-normal text-gray-400">
                    (appended to EVERY AI image prompt on this channel — same look in all scenes)
                  </span>
                </p>
                <textarea
                  className="w-full rounded-lg border border-gray-300 p-2 text-sm"
                  rows={3}
                  placeholder="Grade/mood ONLY, never people or objects — e.g. sepia-toned photorealistic historical reenactment, muted earthy palette, soft dawn light, 35mm film grain. Leave empty for the clean documentary default."
                  value={visualStyleDrafts[ch.id] ?? ch.visual_style_prompt ?? ""}
                  onChange={(e) =>
                    setVisualStyleDrafts((prev) => ({ ...prev, [ch.id]: e.target.value }))
                  }
                />
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    onClick={() => saveVisualStyle(ch)}
                    className="rounded-md border px-3 py-1.5 text-sm hover:bg-gray-100"
                  >
                    Save visual style
                  </button>
                  <label className="text-sm text-gray-500">New visual every:</label>
                  <select
                    className="rounded-md border border-gray-300 p-1.5 text-sm"
                    value={String(visualSegDrafts[ch.id] ?? ch.visual_segment_seconds ?? 5)}
                    onChange={(e) =>
                      setVisualSegDrafts((prev) => ({ ...prev, [ch.id]: Number(e.target.value) }))
                    }
                    title="Long scenes get multiple images, cut every few seconds. More images = more AI cost (Gemini ≈ ₹3.3/image)."
                  >
                    <option value={3}>3 sec (fast cuts, highest cost)</option>
                    <option value={4}>4 sec</option>
                    <option value={5}>5 sec (recommended)</option>
                    <option value={6}>6 sec</option>
                    <option value={8}>8 sec (cheaper)</option>
                    <option value={10}>10 sec (cheapest)</option>
                  </select>
                  <span className="text-xs text-gray-400">
                    Every prompt also carries the video title as a topic anchor, so each scene stays strictly tied to the subject.
                  </span>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    onClick={() => saveTranscript(ch)}
                    className="rounded-md border px-3 py-1.5 text-sm hover:bg-gray-100"
                  >
                    Save transcript
                  </button>
                  {(ch.style_transcript || transcriptDrafts[ch.id]) && (
                    <button
                      onClick={() => removeTranscript(ch)}
                      className="rounded-md border border-red-300 px-3 py-1.5 text-sm text-red-600 hover:bg-red-50"
                    >
                      Remove
                    </button>
                  )}
                  <span className="text-xs text-gray-400">
                    {(transcriptDrafts[ch.id] ?? ch.style_transcript ?? "").length} chars
                  </span>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <input
                    className="min-w-52 flex-1 rounded-lg border border-gray-300 p-2 text-sm"
                    placeholder="Or paste a YouTube video URL to fetch its transcript…"
                    value={ytUrlDrafts[ch.id] || ""}
                    onChange={(e) =>
                      setYtUrlDrafts((prev) => ({ ...prev, [ch.id]: e.target.value }))
                    }
                  />
                  <button
                    onClick={() => fetchTranscriptFromUrl(ch)}
                    disabled={busyKey === `yt-${ch.id}`}
                    className="rounded-md border px-3 py-1.5 text-sm hover:bg-gray-100 disabled:opacity-50"
                  >
                    {busyKey === `yt-${ch.id}` ? "Fetching…" : "Fetch from YouTube"}
                  </button>
                </div>
              </div>

              {ch.tts_provider === "sarvam" && (
                <div className="mt-3 space-y-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <label className="text-sm text-gray-500">Model:</label>
                    <select
                      className="rounded-md border border-gray-300 p-2"
                      value={cardModel(ch)}
                      onChange={(e) => {
                        setModelDrafts((prev) => ({ ...prev, [ch.id]: e.target.value }));
                        setVoiceDrafts((prev) => ({ ...prev, [ch.id]: "" }));
                      }}
                    >
                      {TTS_MODELS.map((m) => (
                        <option key={m.value} value={m.value}>
                          {m.label}
                        </option>
                      ))}
                    </select>
                    <label className="text-sm text-gray-500">Pace:</label>
                    <select
                      className="rounded-md border border-gray-300 p-2"
                      value={String(cardPace(ch))}
                      onChange={(e) =>
                        setPaceDrafts((prev) => ({ ...prev, [ch.id]: Number(e.target.value) }))
                      }
                    >
                      {PACE_PRESETS.map((p) => (
                        <option key={p.value} value={p.value}>
                          {p.label}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <label className="text-sm text-gray-500">Voice:</label>
                    <div className="min-w-56 flex-1">
                      <VoiceSelect
                        model={cardModel(ch)}
                        value={cardVoice(ch)}
                        onChange={(v) =>
                          setVoiceDrafts((prev) => ({ ...prev, [ch.id]: v }))
                        }
                      />
                    </div>
                    <button
                      onClick={() =>
                        previewVoice(`ch-${ch.id}`, {
                          voice_id: cardVoice(ch),
                          tts_model: cardModel(ch),
                          tts_pace: cardPace(ch),
                          language: ch.language,
                        })
                      }
                      className="rounded-md border px-3 py-2 text-sm hover:bg-gray-100"
                    >
                      {previewingKey === `ch-${ch.id}` ? "Playing…" : "▶ Preview"}
                    </button>
                    <button
                      onClick={() => saveVoice(ch)}
                      className="rounded-md border px-3 py-2 text-sm hover:bg-gray-100"
                    >
                      Save voice
                    </button>
                  </div>
                </div>
              )}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
