"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Button, Input } from "../../components/ui";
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
  style_transcript?: string | null;
  style_image_url?: string | null;
  style_image_desc?: string | null;
  style_prompt: string;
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

export default function ChannelsPage() {
  const [channels, setChannels] = useState<Channel[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  // Create-form state
  const [name, setName] = useState("");
  const [language, setLanguage] = useState("te-IN");
  const [ttsProvider, setTtsProvider] = useState("sarvam");
  const [ttsModel, setTtsModel] = useState("bulbul:v3");
  const [voiceId, setVoiceId] = useState("");
  const [ttsPace, setTtsPace] = useState(1.0);
  const [stylePrompt, setStylePrompt] = useState("");

  // Per-card voice drafts
  const [voiceDrafts, setVoiceDrafts] = useState<Record<number, string>>({});
  const [modelDrafts, setModelDrafts] = useState<Record<number, string>>({});
  const [paceDrafts, setPaceDrafts] = useState<Record<number, number>>({});
  const [previewingKey, setPreviewingKey] = useState<string | null>(null);
  const [wmDrafts, setWmDrafts] = useState<Record<number, { text: string; type: string }>>({});
  const [transcriptDrafts, setTranscriptDrafts] = useState<Record<number, string>>({});
  const [ytUrlDrafts, setYtUrlDrafts] = useState<Record<number, string>>({});
  const [musicQueryDrafts, setMusicQueryDrafts] = useState<Record<number, string>>({});
  const [busyKey, setBusyKey] = useState<string | null>(null);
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
    wmDrafts[ch.id] ?? { text: ch.watermark_text || "", type: ch.watermark_type || "" };

  const saveWatermark = async (ch: Channel) => {
    const wm = wmOf(ch);
    setError(null);
    const res = await fetch(`${API}/channels/${ch.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        watermark_text: wm.text.trim() || null,
        watermark_type: wm.type || null,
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

  const create = async (ev: React.FormEvent) => {
    ev.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const res = await fetch(`${API}/channels`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name,
          language,
          tts_provider: ttsProvider,
          voice_id: voiceId || null,
          tts_model: ttsModel,
          tts_pace: ttsPace,
          style_prompt: stylePrompt,
        }),
      });
      if (!res.ok) throw new Error(await res.text());
      setName("");
      setVoiceId("");
      setStylePrompt("");
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to create channel");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="mx-auto max-w-3xl p-6">
      <div className="mb-6 flex items-center justify-between">
        <h1 className="text-2xl font-bold">Channels</h1>
        <Link href="/dashboard" className="text-blue-600 underline">
          ← Dashboard
        </Link>
      </div>

      <form
        onSubmit={create}
        className="mb-8 space-y-3 rounded-lg border bg-white p-4 shadow-sm"
      >
        <h2 className="font-medium">Create channel</h2>
        {error && <p className="text-sm text-red-600">{error}</p>}
        <Input
          placeholder="Channel name"
          value={name}
          onChange={(e) => setName(e.target.value)}
          required
        />
        <select
          className={selectClass}
          value={language}
          onChange={(e) => {
            const lang = e.target.value;
            setLanguage(lang);
            // Sensible defaults per language (★ Telugu voices + deadpan pace)
            if (lang === "te-IN") {
              setVoiceId("priya");
              setTtsPace(0.92);
            } else {
              setVoiceId("shubh");
              setTtsPace(1.0);
            }
          }}
        >
          <option value="te-IN">Telugu (te-IN)</option>
          <option value="en-IN">English — India (en-IN)</option>
          <option value="en-US">English — US (en-US)</option>
        </select>
        <select
          className={selectClass}
          value={ttsProvider}
          onChange={(e) => setTtsProvider(e.target.value)}
        >
          <option value="sarvam">Sarvam (Bulbul voices)</option>
          <option value="elevenlabs">ElevenLabs (coming later)</option>
        </select>
        {ttsProvider === "sarvam" && (
          <>
            <label className="block text-sm font-medium">Voice model</label>
            <select
              className={selectClass}
              value={ttsModel}
              onChange={(e) => {
                setTtsModel(e.target.value);
                setVoiceId("");
              }}
            >
              {TTS_MODELS.map((m) => (
                <option key={m.value} value={m.value}>
                  {m.label}
                </option>
              ))}
            </select>
            <label className="block text-sm font-medium">Voice (★ recommended)</label>
            <VoiceSelect model={ttsModel} value={voiceId} onChange={setVoiceId} />
            <label className="block text-sm font-medium">Pace / style</label>
            <select
              className={selectClass}
              value={String(ttsPace)}
              onChange={(e) => setTtsPace(Number(e.target.value))}
            >
              {PACE_PRESETS.map((p) => (
                <option key={p.value} value={p.value}>
                  {p.label}
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={() =>
                previewVoice("create", {
                  voice_id: voiceId,
                  tts_model: ttsModel,
                  tts_pace: ttsPace,
                  language,
                })
              }
              className="rounded-md border px-3 py-1 text-sm hover:bg-gray-100"
            >
              {previewingKey === "create" ? "Playing…" : "▶ Preview voice"}
            </button>
          </>
        )}
        <textarea
          className="w-full rounded-md border border-gray-300 p-2"
          rows={3}
          placeholder="Style prompt — tone, audience, format rules…"
          value={stylePrompt}
          onChange={(e) => setStylePrompt(e.target.value)}
        />
        <Button type="submit" disabled={saving}>
          {saving ? "Creating…" : "Create channel"}
        </Button>
      </form>

      <h2 className="mb-3 font-medium">Your channels</h2>
      {loading ? (
        <p>Loading…</p>
      ) : channels.length === 0 ? (
        <p className="text-gray-500">No channels yet.</p>
      ) : (
        <div className="space-y-3">
          {channels.map((ch) => (
            <div key={ch.id} className="rounded-lg border bg-white p-4 shadow-sm">
              <div className="flex items-center justify-between">
                <h3 className="font-medium">{ch.name}</h3>
                <span className="flex items-center gap-2 text-sm text-gray-500">
                  {ch.language} · {ch.tts_provider}
                  <button
                    onClick={() =>
                      editingId === ch.id ? setEditingId(null) : startEdit(ch)
                    }
                    className="rounded-md border px-2 py-0.5 text-xs hover:bg-gray-100"
                  >
                    {editingId === ch.id ? "Cancel" : "✏️ Edit"}
                  </button>
                </span>
              </div>
              {editingId === ch.id && profileDrafts[ch.id] && (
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
                      none (videos render voice-only)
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
                  Looped + ducked under narration in every render of this channel.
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
              </div>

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
                  <button
                    onClick={() => saveWatermark(ch)}
                    className="rounded-md border px-3 py-1.5 text-sm hover:bg-gray-100"
                  >
                    Save watermark
                  </button>
                </div>
                <p className="mt-1 text-xs text-gray-400">
                  White bold text at the bottom of every render — recognizable, hard to crop out.
                  Pick ONE style: fixed, or drifting along the bottom edge.
                </p>
              </div>

              <div className="mt-3 space-y-3 rounded-md border bg-gray-50 p-3">
                <p className="text-sm font-medium">
                  🎨 Style reference{" "}
                  <span className="font-normal text-gray-400">
                    (new scripts + image prompts will match this style)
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
          ))}
        </div>
      )}
    </div>
  );
}
