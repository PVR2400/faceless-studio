"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Button, Input } from "../../../components/ui";
import {
  PACE_PRESETS,
  TTS_MODELS,
  voicesForModel,
  type VoiceOption,
} from "../../../lib/voices";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const selectClass = "w-full rounded-xl border border-gray-300 p-2.5 text-sm";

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
  return (
    <select
      className={selectClass}
      value={value}
      onChange={(e) => onChange(e.target.value)}
    >
      <option value="">Default voice for model</option>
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

export default function NewChannelPage() {
  const router = useRouter();
  const [name, setName] = useState("");
  const [language, setLanguage] = useState("te-IN");
  const [ttsProvider, setTtsProvider] = useState("sarvam");
  const [ttsModel, setTtsModel] = useState("bulbul:v3");
  const [voiceId, setVoiceId] = useState("priya");
  const [ttsPace, setTtsPace] = useState(0.92);
  const [stylePrompt, setStylePrompt] = useState("");
  const [introText, setIntroText] = useState("");
  const [subscribeMidText, setSubscribeMidText] = useState("");
  const [subscribeEndText, setSubscribeEndText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [previewing, setPreviewing] = useState(false);

  const previewVoice = async () => {
    setError(null);
    setPreviewing(true);
    try {
      const res = await fetch(`${API}/channels/voice-preview`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          voice_id: voiceId || null,
          tts_model: ttsModel,
          tts_pace: ttsPace,
          language,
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
      setPreviewing(false);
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
          intro_text: introText.trim() || null,
          subscribe_mid_text: subscribeMidText.trim() || null,
          subscribe_end_text: subscribeEndText.trim() || null,
        }),
      });
      if (!res.ok) throw new Error(await res.text());
      router.push("/channels");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to create channel");
      setSaving(false);
    }
  };

  return (
    <main className="mx-auto max-w-2xl px-4 py-8 sm:px-6">
      <Link href="/channels" className="text-sm font-bold text-indigo-600 hover:underline">
        ← All channels
      </Link>
      <h1 className="mt-3 text-3xl font-extrabold tracking-tight text-slate-900">
        Create New Channel
      </h1>
      <p className="mt-1 text-sm text-gray-500">
        Set the language, voice, and style once — every video inherits them.
        You can change everything later from the channel list.
      </p>

      <form
        onSubmit={create}
        className="mt-6 space-y-4 rounded-3xl border border-gray-100 bg-white p-6 shadow-sm"
      >
        {error && (
          <p className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600">{error}</p>
        )}

        <div>
          <label className="mb-1 block text-sm font-semibold text-slate-700">
            Channel name
          </label>
          <Input
            placeholder="e.g. Telugu Docs"
            value={name}
            onChange={(e) => setName(e.target.value)}
            required
            className="rounded-xl border-gray-300 p-2.5"
          />
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-sm font-semibold text-slate-700">
              Language
            </label>
            <select
              className={selectClass}
              value={language}
              onChange={(e) => {
                const lang = e.target.value;
                setLanguage(lang);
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
          </div>
          <div>
            <label className="mb-1 block text-sm font-semibold text-slate-700">
              Voice provider
            </label>
            <select
              className={selectClass}
              value={ttsProvider}
              onChange={(e) => setTtsProvider(e.target.value)}
            >
              <option value="sarvam">Sarvam (Bulbul voices)</option>
              <option value="elevenlabs">ElevenLabs (coming later)</option>
            </select>
          </div>
        </div>

        {ttsProvider === "sarvam" && (
          <>
            <div>
              <label className="mb-1 block text-sm font-semibold text-slate-700">
                Voice model
              </label>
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
            </div>
            <div>
              <label className="mb-1 block text-sm font-semibold text-slate-700">
                Voice <span className="font-normal text-gray-400">(★ recommended)</span>
              </label>
              <VoiceSelect model={ttsModel} value={voiceId} onChange={setVoiceId} />
            </div>
            <div>
              <label className="mb-1 block text-sm font-semibold text-slate-700">
                Pace / style
              </label>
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
            </div>
            <button
              type="button"
              onClick={previewVoice}
              disabled={previewing}
              className="rounded-lg border px-3 py-1.5 text-sm font-semibold hover:bg-gray-50 disabled:opacity-50"
            >
              {previewing ? "Playing…" : "▶ Preview voice"}
            </button>
          </>
        )}

        <div>
          <label className="mb-1 block text-sm font-semibold text-slate-700">
            Style prompt
          </label>
          <textarea
            className="w-full rounded-xl border border-gray-300 p-2.5 text-sm"
            rows={4}
            placeholder="Tone, audience, format rules — e.g. Documentary tone, hook in first 15 seconds, simple words for village audience…"
            value={stylePrompt}
            onChange={(e) => setStylePrompt(e.target.value)}
          />
        </div>

        <div className="space-y-3 rounded-2xl border border-gray-100 bg-gray-50 p-4">
          <p className="text-sm font-bold text-slate-800">
            🎬 Intro & subscribe notes{" "}
            <span className="font-normal text-gray-400">(optional — spoken in every video)</span>
          </p>
          <div>
            <label className="mb-1 block text-xs font-semibold text-gray-500">Introduction (start)</label>
            <textarea className="w-full rounded-xl border border-gray-300 p-2.5 text-sm" rows={2} value={introText} onChange={(e) => setIntroText(e.target.value)} placeholder="Opening line of every video…" />
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-gray-500">Subscribe reminder (middle)</label>
            <textarea className="w-full rounded-xl border border-gray-300 p-2.5 text-sm" rows={2} value={subscribeMidText} onChange={(e) => setSubscribeMidText(e.target.value)} placeholder="Mid-video subscribe reminder…" />
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-gray-500">Subscribe note (end)</label>
            <textarea className="w-full rounded-xl border border-gray-300 p-2.5 text-sm" rows={2} value={subscribeEndText} onChange={(e) => setSubscribeEndText(e.target.value)} placeholder="Closing line of every video…" />
          </div>
        </div>

        <div className="flex gap-2 pt-1">
          <button
            type="submit"
            disabled={saving}
            className="rounded-xl bg-gradient-to-r from-indigo-500 to-violet-500 px-6 py-2.5 text-sm font-bold text-white shadow-lg shadow-indigo-500/25 transition hover:opacity-90 disabled:opacity-50"
          >
            {saving ? "Creating…" : "➕ Create channel"}
          </button>
          <Link
            href="/channels"
            className="rounded-xl border px-5 py-2.5 text-sm font-semibold text-slate-600 hover:bg-gray-50"
          >
            Cancel
          </Link>
        </div>
      </form>
    </main>
  );
}
