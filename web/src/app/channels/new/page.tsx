"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Input } from "../../../components/ui";
import {
  PACE_PRESETS,
  TTS_MODELS,
  voicesForModel,
  type VoiceOption,
} from "../../../lib/voices";

const API = "/backend"; // same-origin proxy: checks login, adds the API key
const selectClass = "w-full rounded-lg border border-gray-300 bg-white px-2.5 py-1.5 text-sm";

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

  const lbl = "mb-1 block text-[11px] font-bold uppercase tracking-wide text-slate-500";
  const ta = "w-full rounded-lg border border-gray-300 px-2.5 py-1.5 text-[15px] leading-relaxed";
  const card = "space-y-2.5 rounded-xl border border-gray-100 bg-white p-3 shadow-sm";

  return (
    <main className="mx-auto w-full max-w-5xl p-4">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-extrabold tracking-tight text-slate-900">➕ New channel</h1>
          <p className="text-xs text-gray-500">
            Set language, voice and style once — every video inherits them. Change anything later.
          </p>
        </div>
        <Link href="/channels" className="text-sm font-semibold text-indigo-600 hover:underline">
          ← Channels
        </Link>
      </div>

      <form onSubmit={create} className="space-y-3">
        <div className="grid gap-3 lg:grid-cols-2">
          {/* Left: basics + voice */}
          <section className={card}>
            <h2 className="text-sm font-extrabold text-slate-800">📺 Channel &amp; voice</h2>
            <div>
              <label className={lbl}>Channel name</label>
              <Input
                placeholder="e.g. Telugu Docs"
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
                className="w-full rounded-lg border border-gray-300 px-2.5 py-1.5 text-sm"
              />
            </div>
            <div className="grid gap-2 sm:grid-cols-2">
              <div>
                <label className={lbl}>Language</label>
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
                <label className={lbl}>Voice provider</label>
                <select className={selectClass} value={ttsProvider} onChange={(e) => setTtsProvider(e.target.value)}>
                  <option value="sarvam">Sarvam (Bulbul)</option>
                  <option value="elevenlabs">ElevenLabs (later)</option>
                </select>
              </div>
              {ttsProvider === "sarvam" && (
                <>
                  <div>
                    <label className={lbl}>Voice model</label>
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
                    <label className={lbl}>Pace</label>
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
                </>
              )}
            </div>
            {ttsProvider === "sarvam" && (
              <div>
                <label className={lbl}>
                  Voice <span className="font-normal normal-case tracking-normal text-gray-400">· ★ recommended</span>
                </label>
                <div className="flex gap-2">
                  <div className="min-w-0 flex-1">
                    <VoiceSelect model={ttsModel} value={voiceId} onChange={setVoiceId} />
                  </div>
                  <button
                    type="button"
                    onClick={previewVoice}
                    disabled={previewing}
                    className="shrink-0 rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-sm font-semibold text-slate-700 hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700 disabled:opacity-50"
                  >
                    {previewing ? "Playing…" : "🔊 Preview"}
                  </button>
                </div>
              </div>
            )}
          </section>

          {/* Right: style + intro/subscribe */}
          <section className={card}>
            <h2 className="text-sm font-extrabold text-slate-800">✍️ Style &amp; notes</h2>
            <div>
              <label className={lbl}>Style prompt</label>
              <textarea
                className={ta}
                rows={3}
                placeholder="Tone, audience, format rules — e.g. Documentary tone, hook in first 15 seconds, simple words for village audience…"
                value={stylePrompt}
                onChange={(e) => setStylePrompt(e.target.value)}
              />
            </div>
            <p
              className={`${lbl} mb-0 border-t border-gray-100 pt-2`}
              title="Optional — spoken verbatim in every video at the start, middle and end"
            >
              🎬 Intro &amp; subscribe notes{" "}
              <span className="font-normal normal-case tracking-normal text-gray-400">· optional</span>
            </p>
            {(
              [
                ["Start", introText, setIntroText, "Opening line of every video…"],
                ["Middle", subscribeMidText, setSubscribeMidText, "Mid-video subscribe reminder…"],
                ["End", subscribeEndText, setSubscribeEndText, "Closing line of every video…"],
              ] as const
            ).map(([label, value, set, ph]) => (
              <div key={label} className="flex items-start gap-2">
                <span className="w-14 shrink-0 pt-1.5 text-[11px] font-bold uppercase tracking-wide text-slate-400">
                  {label}
                </span>
                <textarea className={ta.replace("text-[15px]", "text-[17px]")} rows={2} value={value} onChange={(e) => set(e.target.value)} placeholder={ph} />
              </div>
            ))}
          </section>
        </div>

        {/* Submit bar */}
        <div className="flex flex-wrap items-center justify-end gap-2">
          {error && <p className="mr-auto rounded-lg bg-red-50 px-3 py-1.5 text-sm text-red-600">{error}</p>}
          <Link
            href="/channels"
            className="rounded-lg border bg-white px-4 py-2 text-sm font-semibold text-slate-600 hover:bg-gray-50"
          >
            Cancel
          </Link>
          <button
            type="submit"
            disabled={saving}
            className="rounded-lg bg-gradient-to-r from-indigo-500 to-violet-500 px-4 py-2 text-sm font-bold text-white shadow-md shadow-indigo-500/25 transition hover:opacity-90 disabled:opacity-50"
          >
            {saving ? "Creating…" : "➕ Create channel"}
          </button>
        </div>
      </form>
    </main>
  );
}
