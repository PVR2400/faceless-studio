"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Button, Input, SaveButton } from "../../components/ui";
import MusicPicker from "../../components/MusicPicker";
import HostClips from "./HostClips";
import HostFaces from "./HostFaces";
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

const API = "/backend"; // same-origin proxy: checks login, adds the API key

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

// Compact layout tokens
const ROW_GRID =
  "grid grid-cols-[1.75rem_minmax(0,1fr)_auto] items-center gap-3 md:grid-cols-[1.75rem_minmax(0,1.4fr)_minmax(0,1fr)_auto] lg:grid-cols-[1.75rem_minmax(0,1.4fr)_minmax(0,1.2fr)_minmax(0,1fr)_auto]";
const CARD = "space-y-2 rounded-xl border border-gray-100 bg-white p-3 shadow-sm";
const CARD_H = "text-sm font-extrabold text-slate-800";
const SEL =
  "rounded-lg border border-gray-300 bg-white px-2 py-1.5 text-sm focus:border-indigo-400 focus:outline-none focus:ring-2 focus:ring-indigo-100";
const TA =
  "w-full rounded-lg border border-gray-300 px-2.5 py-1.5 text-[15px] leading-relaxed focus:border-indigo-400 focus:outline-none focus:ring-2 focus:ring-indigo-100";
const BTN =
  "rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-sm font-semibold text-slate-700 transition hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700 disabled:opacity-50";
const BTN_PRIMARY =
  "rounded-lg bg-gradient-to-r from-indigo-500 to-violet-500 px-3 py-1.5 text-sm font-bold text-white shadow-sm transition hover:opacity-90 disabled:opacity-50";
const BTN_DANGER =
  "rounded-lg border border-red-300 px-2.5 py-1.5 text-sm text-red-600 hover:bg-red-50";

// List mode (no channelId): compact rows, click a row to open its editor page.
// Detail mode (channelId): the full editor for that one channel at /channels/<id>.
export default function ChannelsView({ channelId }: { channelId?: number }) {
  const router = useRouter();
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

  const saveVoice = async (ch: Channel): Promise<boolean> => {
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
    if (!res.ok) {
      setError(`Save failed (${res.status})`);
      return false;
    }
    await load();
    return true;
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
  };

  const saveProfile = async (ch: Channel): Promise<boolean> => {
    const d = profileDrafts[ch.id];
    if (!d) return false;
    setError(null);
    const res = await fetch(`${API}/channels/${ch.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(d),
    });
    if (!res.ok) {
      setError(`Save failed (${res.status})`);
      return false;
    }
    await load();
    return true;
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

  const saveCta = async (ch: Channel): Promise<boolean> => {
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
    if (!res.ok) {
      setError(`Save failed (${res.status})`);
      return false;
    }
    await load();
    return true;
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

  const saveOverlayPlaylist = async (ch: Channel): Promise<boolean> => {
    setError(null);
    const res = await fetch(`${API}/channels/${ch.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ overlay_playlist: JSON.stringify(plOf(ch)) }),
    });
    if (!res.ok) {
      setError(`Overlay save failed (${res.status})`);
      return false;
    }
    await load();
    return true;
  };

  const saveWatermark = async (ch: Channel): Promise<boolean> => {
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
    if (!res.ok) {
      setError(`Watermark save failed (${res.status})`);
      return false;
    }
    await load();
    return true;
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

  const saveTranscript = async (ch: Channel): Promise<boolean> => {
    setError(null);
    const res = await fetch(`${API}/channels/${ch.id}/style-transcript`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        transcript: transcriptDrafts[ch.id] ?? ch.style_transcript ?? "",
      }),
    });
    if (!res.ok) {
      setError(`Save failed (${res.status})`);
      return false;
    }
    await load();
    return true;
  };

  const saveVisualStyle = async (ch: Channel): Promise<boolean> => {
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
    if (!res.ok) {
      setError(`Save failed (${res.status})`);
      return false;
    }
    await load();
    return true;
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


  // Detail mode: seed the profile draft once the channel has loaded.
  const current = channelId != null ? channels.find((c) => c.id === channelId) : undefined;
  useEffect(() => {
    if (current && !profileDrafts[current.id]) startEdit(current);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [current?.id]);

  const renderPanel = (ch: Channel) => (
                <div className="grid gap-3 border-t border-gray-100 bg-slate-50/70 p-3 lg:grid-cols-2">
                  {/* ── Left column ── */}
                  <div className="space-y-3">
                    {/* Profile */}
                    {profileDrafts[ch.id] && (
                      <section className={CARD}>
                        <h4 className={CARD_H}>📺 Profile</h4>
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
                            className={SEL}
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
                            className={SEL}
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
                          className={TA}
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
                        <SaveButton onSave={() => saveProfile(ch)} className={BTN_PRIMARY}>
                          💾 Save profile
                        </SaveButton>
                      </section>
                    )}

                    {/* Voice */}
                    {ch.tts_provider === "sarvam" && (
                      <section className={CARD}>
                        <h4 className={CARD_H}>🎙️ Voice</h4>
                        <div className="flex flex-wrap items-center gap-2">
                          <select
                            className={SEL}
                            value={cardModel(ch)}
                            onChange={(e) => {
                              setModelDrafts((prev) => ({ ...prev, [ch.id]: e.target.value }));
                              setVoiceDrafts((prev) => ({ ...prev, [ch.id]: "" }));
                            }}
                            title="Voice model"
                          >
                            {TTS_MODELS.map((m) => (
                              <option key={m.value} value={m.value}>
                                {m.label}
                              </option>
                            ))}
                          </select>
                          <select
                            className={SEL}
                            value={String(cardPace(ch))}
                            onChange={(e) =>
                              setPaceDrafts((prev) => ({ ...prev, [ch.id]: Number(e.target.value) }))
                            }
                            title="Speaking pace"
                          >
                            {PACE_PRESETS.map((p) => (
                              <option key={p.value} value={p.value}>
                                {p.label}
                              </option>
                            ))}
                          </select>
                        </div>
                        <div className="flex flex-wrap items-center gap-2">
                          <div className="min-w-52 flex-1">
                            <VoiceSelect
                              model={cardModel(ch)}
                              value={cardVoice(ch)}
                              onChange={(v) => setVoiceDrafts((prev) => ({ ...prev, [ch.id]: v }))}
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
                            className={BTN}
                          >
                            {previewingKey === `ch-${ch.id}` ? "Playing…" : "🔊 Preview"}
                          </button>
                          <SaveButton onSave={() => saveVoice(ch)} className={BTN_PRIMARY}>
                            💾 Save
                          </SaveButton>
                        </div>
                      </section>
                    )}

                    {/* Music */}
                    <section className={CARD}>
                      <h4
                        className={CARD_H}
                        title="Looped + ducked under narration in every generated video of this channel. One short tune is enough — it repeats automatically."
                      >
                        🎵 Background music
                      </h4>
                      <div className="flex flex-wrap items-center gap-2">
                        {ch.music_url ? (
                          <audio controls src={absUrl(ch.music_url)} className="h-8 min-w-0 flex-1" />
                        ) : (
                          <span className="flex-1 text-xs text-gray-500">None — videos are voice-only.</span>
                        )}
                        <label className={`${BTN} cursor-pointer`}>
                          ⬆ {ch.music_url ? "Replace" : "Upload"}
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
                          <button onClick={() => removeChannelMusic(ch)} className={BTN_DANGER} title="Remove music">
                            ✕
                          </button>
                        )}
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        <input
                          className="min-w-40 flex-1 rounded-lg border border-gray-300 px-2.5 py-1.5 text-sm"
                          placeholder="Mood — e.g. calm documentary piano"
                          value={musicQueryDrafts[ch.id] || ""}
                          onChange={(e) =>
                            setMusicQueryDrafts((prev) => ({ ...prev, [ch.id]: e.target.value }))
                          }
                        />
                        <button
                          onClick={() => fetchChannelMusic(ch)}
                          disabled={busyKey === `music-${ch.id}`}
                          className={BTN}
                        >
                          {busyKey === `music-${ch.id}` ? "Fetching…" : "Fetch"}
                        </button>
                        <button
                          onClick={() => setPickerOpenFor((prev) => (prev === ch.id ? null : ch.id))}
                          className="rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-1.5 text-sm font-bold text-indigo-700 hover:bg-indigo-100"
                        >
                          {pickerOpenFor === ch.id ? "Close library" : "📚 Library / Generate"}
                        </button>
                      </div>
                      {pickerOpenFor === ch.id && (
                        <MusicPicker
                          onUseUrl={(url) => useMusicUrl(ch, url)}
                          onGenerate={(mood, secs) => generateMusic(ch, mood, secs)}
                        />
                      )}
                    </section>

                    {/* The creator's recorded clips for Facts videos */}
                    <section className={CARD}>
                      <h4 className={CARD_H}>🎥 My recorded clips · Facts videos</h4>
                      <HostClips channelId={ch.id} channelLanguage={ch.language} />
                    </section>

                    {/* The creator's photos for Facts thumbnails */}
                    <section className={CARD}>
                      <h4 className={CARD_H}>📸 Thumbnail photos · Facts videos</h4>
                      <HostFaces channelId={ch.id} />
                    </section>

                    {/* Watermark */}
                    <section className={CARD}>
                      <h4
                        className={CARD_H}
                        title="White bold text at the bottom of every generated video — fixed or drifting. Stripping crops the bottom of source visuals to remove provider watermarks."
                      >
                        💧 Watermark
                      </h4>
                      <div className="flex flex-wrap items-center gap-2">
                        <input
                          className="min-w-36 flex-1 rounded-lg border border-gray-300 px-2.5 py-1.5 text-base"
                          placeholder="@YourChannel"
                          value={wmOf(ch).text}
                          onChange={(e) =>
                            setWmDrafts((prev) => ({ ...prev, [ch.id]: { ...wmOf(ch), text: e.target.value } }))
                          }
                        />
                        <select
                          className={SEL}
                          value={wmOf(ch).type}
                          onChange={(e) =>
                            setWmDrafts((prev) => ({ ...prev, [ch.id]: { ...wmOf(ch), type: e.target.value } }))
                          }
                          title="Watermark style"
                        >
                          <option value="">Off</option>
                          <option value="static">Static</option>
                          <option value="motion">Drifting</option>
                        </select>
                        <select
                          className={SEL}
                          value={wmOf(ch).strip}
                          onChange={(e) =>
                            setWmDrafts((prev) => ({ ...prev, [ch.id]: { ...wmOf(ch), strip: e.target.value } }))
                          }
                          title="Crop this much off the bottom of every visual when generating to strip provider watermarks"
                        >
                          <option value="">No strip</option>
                          <option value="0.08">Strip 8%</option>
                          <option value="0.12">Strip 12%</option>
                          <option value="0.15">Strip 15%</option>
                        </select>
                        <SaveButton onSave={() => saveWatermark(ch)} className={BTN_PRIMARY}>
                          💾 Save
                        </SaveButton>
                      </div>
                    </section>
                  </div>

                  {/* ── Right column ── */}
                  <div className="space-y-3">
                    {/* Intro & subscribe */}
                    <section className={CARD}>
                      <div className="flex items-center justify-between gap-2">
                        <h4
                          className={CARD_H}
                          title="Spoken verbatim in every new video on this channel (Automated + Manual): start · middle · end"
                        >
                          🎬 Intro &amp; subscribe notes
                        </h4>
                        <button
                          onClick={() => generateCta(ch)}
                          disabled={busyKey === `cta-${ch.id}`}
                          title="Draft intro + subscribe lines with Claude AI from this channel's name/style — review them here, then Save"
                          className="rounded-lg border border-indigo-300 bg-indigo-50 px-2.5 py-1 text-xs font-semibold text-indigo-700 hover:bg-indigo-100 disabled:opacity-50"
                        >
                          {busyKey === `cta-${ch.id}` ? "Generating…" : "✨ Generate with AI"}
                        </button>
                      </div>
                      {(
                        [
                          ["intro", "Start"],
                          ["mid", "Middle"],
                          ["end", "End"],
                        ] as const
                      ).map(([key, label]) => (
                        <div key={key} className="flex items-start gap-2">
                          <label className="w-14 shrink-0 pt-1.5 text-[11px] font-bold uppercase tracking-wide text-slate-500">
                            {label}
                          </label>
                          <textarea
                            className={TA.replace("text-[15px]", "text-[17px]")}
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
                      <SaveButton onSave={() => saveCta(ch)} className={BTN_PRIMARY}>
                        💾 Save notes
                      </SaveButton>
                    </section>

                    {/* Ads */}
                    <section className={CARD}>
                      <h4
                        className={CARD_H}
                        title="Default rotation for renders — each ad plays its slot, then loops"
                      >
                        📢 On-screen ads
                      </h4>
                      <OverlayPlaylistEditor
                        items={plOf(ch)}
                        onChange={(items) => setPlDrafts((prev) => ({ ...prev, [ch.id]: items }))}
                        onUploadImage={(file) => uploadChannelOverlay(ch, file)}
                      />
                      <SaveButton onSave={() => saveOverlayPlaylist(ch)} className={BTN_PRIMARY}>
                        💾 Save ads
                      </SaveButton>
                    </section>

                    {/* Visual style */}
                    <section className={CARD}>
                      <h4
                        className={CARD_H}
                        title="Appended to EVERY AI image prompt on this channel — same look in all scenes. Every prompt also carries the video title as a topic anchor."
                      >
                        🎨 Visual style lock
                      </h4>
                      <textarea
                        className={TA}
                        rows={2}
                        placeholder="Grade/mood ONLY, never people or objects — e.g. sepia-toned photorealistic reenactment, muted earthy palette, soft dawn light, 35mm grain. Empty = clean documentary default."
                        value={visualStyleDrafts[ch.id] ?? ch.visual_style_prompt ?? ""}
                        onChange={(e) =>
                          setVisualStyleDrafts((prev) => ({ ...prev, [ch.id]: e.target.value }))
                        }
                      />
                      <div className="flex flex-wrap items-center gap-2">
                        <select
                          className={SEL}
                          value={String(visualSegDrafts[ch.id] ?? ch.visual_segment_seconds ?? 5)}
                          onChange={(e) =>
                            setVisualSegDrafts((prev) => ({ ...prev, [ch.id]: Number(e.target.value) }))
                          }
                          title="Long scenes get multiple images, cut every few seconds. More images = more AI cost (Gemini ≈ ₹3.3/image)."
                        >
                          <option value={3}>New visual every 3s (highest cost)</option>
                          <option value={4}>New visual every 4s</option>
                          <option value={5}>New visual every 5s (recommended)</option>
                          <option value={6}>New visual every 6s</option>
                          <option value={8}>New visual every 8s (cheaper)</option>
                          <option value={10}>New visual every 10s (cheapest)</option>
                        </select>
                        <SaveButton onSave={() => saveVisualStyle(ch)} className={BTN_PRIMARY}>
                          💾 Save
                        </SaveButton>
                      </div>
                    </section>

                    {/* Style reference */}
                    <section className={CARD}>
                      <h4
                        className={CARD_H}
                        title="New scripts match this reference's structure, pacing and hook style — content is not copied."
                      >
                        🧭 Style reference
                      </h4>
                      <div className="flex flex-wrap items-center gap-2">
                        {ch.style_image_url && (
                          // eslint-disable-next-line @next/next/no-img-element
                          <img
                            src={absUrl(ch.style_image_url)}
                            alt="Style reference"
                            className="h-12 rounded-md object-cover"
                            title={ch.style_image_desc || ""}
                          />
                        )}
                        <label className={`${BTN} cursor-pointer`}>
                          {busyKey === `styleimg-${ch.id}`
                            ? "Analyzing…"
                            : ch.style_image_url
                              ? "⬆ Replace image"
                              : "⬆ Style image"}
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
                          <button onClick={() => removeStyleImage(ch)} className={BTN_DANGER} title="Remove style image">
                            ✕
                          </button>
                        )}
                      </div>
                      {ch.style_image_desc && (
                        <p className="line-clamp-2 text-xs text-gray-500" title={ch.style_image_desc}>
                          {ch.style_image_desc}
                        </p>
                      )}
                      <textarea
                        className={TA}
                        rows={3}
                        placeholder="Paste a reference video's transcript (YouTube → ⋯ → Open transcript → copy)…"
                        value={transcriptDrafts[ch.id] ?? ch.style_transcript ?? ""}
                        onChange={(e) =>
                          setTranscriptDrafts((prev) => ({ ...prev, [ch.id]: e.target.value }))
                        }
                      />
                      <div className="flex flex-wrap items-center gap-2">
                        <input
                          className="min-w-40 flex-1 rounded-lg border border-gray-300 px-2.5 py-1.5 text-sm"
                          placeholder="…or a YouTube URL to fetch its transcript"
                          value={ytUrlDrafts[ch.id] || ""}
                          onChange={(e) => setYtUrlDrafts((prev) => ({ ...prev, [ch.id]: e.target.value }))}
                        />
                        <button
                          onClick={() => fetchTranscriptFromUrl(ch)}
                          disabled={busyKey === `yt-${ch.id}`}
                          className={BTN}
                        >
                          {busyKey === `yt-${ch.id}` ? "Fetching…" : "Fetch"}
                        </button>
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        <SaveButton onSave={() => saveTranscript(ch)} className={BTN_PRIMARY}>
                          💾 Save transcript
                        </SaveButton>
                        {(ch.style_transcript || transcriptDrafts[ch.id]) && (
                          <button onClick={() => removeTranscript(ch)} className={BTN_DANGER}>
                            Remove
                          </button>
                        )}
                        <span className="text-[11px] text-gray-400">
                          {(transcriptDrafts[ch.id] ?? ch.style_transcript ?? "").length} chars
                        </span>
                      </div>
                    </section>
                  </div>
                </div>
  );

  if (channelId != null) {
    return (
      <div className="mx-auto w-full max-w-6xl p-4">
        <div className="mb-3 flex flex-wrap items-center gap-2.5 rounded-xl border border-gray-100 bg-white px-3 py-2 shadow-sm">
          <Link
            href="/channels"
            title="All channels"
            className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-gray-200 text-sm text-slate-500 transition hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700"
          >
            ←
          </Link>
          <h1 className="min-w-0 flex-1 truncate text-lg font-extrabold text-slate-900" title={current?.name}>
            {current ? current.name : loading ? "Loading…" : "Channel not found"}
          </h1>
          {current && (
            <>
              <span className="text-xs text-gray-400">
                {current.language} · {current.tts_provider}
              </span>
              <Link
                href={`/videos?channel_id=${current.id}`}
                className="rounded-lg border border-indigo-200 bg-indigo-50 px-2.5 py-1 text-xs font-bold text-indigo-700 transition hover:bg-indigo-100"
              >
                🎬 Videos
              </Link>
              <Link
                href={`/videos/new?channel_id=${current.id}`}
                className="rounded-lg bg-slate-900 px-2.5 py-1 text-xs font-bold text-white transition hover:bg-slate-700"
              >
                + New video
              </Link>
            </>
          )}
        </div>
        {error && <p className="mb-3 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600">{error}</p>}
        {current && (
          <div className="overflow-hidden rounded-xl border border-gray-100 shadow-sm">{renderPanel(current)}</div>
        )}
      </div>
    );
  }

  return (
    <div className="mx-auto w-full max-w-6xl p-4">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-extrabold tracking-tight text-slate-900">
            Your Channels
          </h1>
          <p className="text-sm text-gray-500">
            {channels.length} channel{channels.length === 1 ? "" : "s"} · click a channel to modify voice, music, watermark & style
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link
            href="/channels/clone"
            className="rounded-xl border bg-white px-3.5 py-2 text-sm font-bold text-slate-700 transition hover:bg-gray-50"
          >
            🔗 Clone from YouTube
          </Link>
          <Link
            href="/channels/new"
            className="rounded-xl bg-gradient-to-r from-indigo-500 to-violet-500 px-4 py-2 text-sm font-bold text-white shadow-md shadow-indigo-500/25 transition hover:opacity-90"
          >
            ➕ New Channel
          </Link>
        </div>
      </div>
      {error && (
        <p className="mb-4 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600">{error}</p>
      )}


      {loading ? (
        <p>Loading…</p>
      ) : channels.length === 0 ? (
        <div className="rounded-xl border border-dashed border-gray-300 bg-white/60 p-6 text-center">
          <p className="text-2xl">📺</p>
          <p className="mt-1.5 font-bold text-slate-800">No channels yet</p>
          <p className="mt-1 text-sm text-gray-500">Create your first channel to start publishing faceless videos.</p>
          <Link href="/channels/new" className="mt-3 inline-block rounded-lg bg-gradient-to-r from-indigo-500 to-violet-500 px-4 py-2 text-sm font-bold text-white shadow-md shadow-indigo-500/25 transition hover:opacity-90">
            ➕ Create New Channel
          </Link>
        </div>
      ) : (
        <div className="overflow-hidden rounded-xl border border-gray-100 bg-white shadow-sm">
          <div className={`${ROW_GRID} border-b bg-slate-50 px-4 py-2 text-[10px] font-bold uppercase tracking-wider text-gray-400`}>
            <span>#</span>
            <span>Channel</span>
            <span className="hidden lg:block">Voice</span>
            <span className="hidden md:block">Music · Watermark</span>
            <span className="text-right">Actions</span>
          </div>
          {channels.map((ch, i) => (
            <div key={ch.id} className="border-b border-gray-100 last:border-b-0">
              <div
                className={`${ROW_GRID} cursor-pointer px-4 py-2 transition hover:bg-indigo-50/40`}
                title="Open channel settings"
                onClick={(e) => {
                  if ((e.target as HTMLElement).closest("a,button")) return;
                  router.push(`/channels/${ch.id}`);
                }}
              >
                <span className="text-xs font-semibold text-slate-400">{i + 1}</span>
                <div className="flex min-w-0 items-center gap-2.5">
                  <div
                    className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br text-sm font-extrabold text-white shadow-sm ${CHANNEL_GRADIENTS[i % CHANNEL_GRADIENTS.length]}`}
                  >
                    {ch.name.trim().charAt(0).toUpperCase() || "?"}
                  </div>
                  <div className="min-w-0">
                    <h3 className="truncate text-base font-extrabold leading-tight text-slate-900" title={ch.name}>
                      <Link href={`/channels/${ch.id}`} className="hover:text-indigo-700 hover:underline">
                        {ch.name}
                      </Link>
                    </h3>
                    <p className="truncate text-[11px] text-gray-400">
                      {ch.language} · {ch.tts_provider} · {fmtDate(ch.created_at)}
                    </p>
                  </div>
                </div>
                <span
                  className="hidden min-w-0 truncate text-xs font-semibold text-indigo-700 lg:block"
                  title={`${ch.tts_model || "bulbul:v3"} · ${ch.tts_pace || 1.0}×`}
                >
                  🎙 {voiceLabel(ch.tts_model || "bulbul:v3", ch.voice_id)}{" "}
                  <span className="font-normal text-gray-400">
                    · {ch.tts_model || "bulbul:v3"} · {ch.tts_pace || 1.0}×
                  </span>
                </span>
                <span className="hidden min-w-0 items-center gap-1.5 md:flex">
                  <span
                    className={`shrink-0 rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                      ch.music_url ? "bg-fuchsia-50 text-fuchsia-700" : "bg-gray-50 text-gray-400"
                    }`}
                  >
                    🎵 {ch.music_url ? "Music" : "No music"}
                  </span>
                  <span
                    className="min-w-0 truncate rounded-full bg-cyan-50 px-2 py-0.5 text-xs font-semibold text-cyan-700"
                    title={ch.watermark_text ? `${ch.watermark_text} (${ch.watermark_type || "static"})` : "No watermark"}
                  >
                    💧 {ch.watermark_text || "—"}
                  </span>
                </span>
                <span className="flex shrink-0 items-center justify-end gap-1.5">
                  <Link
                    href={`/videos?channel_id=${ch.id}`}
                    className="rounded-lg border border-indigo-200 bg-indigo-50 px-2.5 py-1 text-xs font-bold text-indigo-700 transition hover:bg-indigo-100"
                  >
                    🎬 Videos
                  </Link>
                  <Link
                    href={`/videos/new?channel_id=${ch.id}`}
                    className="rounded-lg bg-slate-900 px-2.5 py-1 text-xs font-bold text-white transition hover:bg-slate-700"
                  >
                    + New
                  </Link>
                </span>
              </div>

            </div>
          ))}
        </div>
      )}
    </div>
  );
}
