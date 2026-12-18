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

type Analysis = {
  video_id: string;
  title: string;
  channel_name: string;
  duration_seconds: number | null;
  view_count: number | null;
  language: string;
  thumbnail_base64: string;
  thumbnail_mime: string;
  style_image_desc: string;
  transcript: string;
  stats: {
    word_count: number;
    wpm: number | null;
    median_sentence_words: number | null;
    question_count: number;
    hook_text: string;
  };
  suggestion: {
    tts_model: string;
    voice_id: string;
    tts_pace: number;
    detected_style: string;
  };
  style_prompt_draft: string;
  warnings?: string[];
};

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
    <select className={selectClass} value={value} onChange={(e) => onChange(e.target.value)}>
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

const LANGS = ["te-IN", "en-IN", "en-US", "hi-IN"];

export default function CloneChannelPage() {
  const router = useRouter();
  const [url, setUrl] = useState("");
  const [analyzing, setAnalyzing] = useState(false);
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Prefilled form state (set from analysis)
  const [name, setName] = useState("");
  const [language, setLanguage] = useState("te-IN");
  const [ttsModel, setTtsModel] = useState("bulbul:v4-flash");
  const [voiceId, setVoiceId] = useState("");
  const [ttsPace, setTtsPace] = useState(1.0);
  const [stylePrompt, setStylePrompt] = useState("");
  const [watermarkText, setWatermarkText] = useState("");
  const [watermarkType, setWatermarkType] = useState("static");
  const [transcript, setTranscript] = useState("");
  const [saving, setSaving] = useState(false);

  const analyze = async () => {
    setError(null);
    setAnalyzing(true);
    try {
      const res = await fetch(`${API}/channels/clone-analyze`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url }),
      });
      if (!res.ok) {
        const b = await res.json().catch(() => ({}));
        throw new Error(b?.detail || `Analysis failed (${res.status})`);
      }
      const a: Analysis = await res.json();
      setAnalysis(a);
      setName(a.channel_name || "");
      setLanguage(LANGS.includes(a.language) ? a.language : "en-IN");
      setTtsModel(a.suggestion.tts_model || "bulbul:v3");
      setVoiceId(a.suggestion.voice_id || "");
      setTtsPace(a.suggestion.tts_pace || 1.0);
      setStylePrompt(a.style_prompt_draft || "");
      setWatermarkText(a.channel_name || "");
      setTranscript(a.transcript || "");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Analysis failed");
    } finally {
      setAnalyzing(false);
    }
  };

  const createFromClone = async (ev: React.FormEvent) => {
    ev.preventDefault();
    if (!analysis) return;
    setSaving(true);
    setError(null);
    try {
      const res = await fetch(`${API}/channels`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name,
          language,
          tts_provider: "sarvam",
          voice_id: voiceId || null,
          tts_model: ttsModel,
          tts_pace: ttsPace,
          style_prompt: stylePrompt,
          style_transcript: transcript || null,
          style_image_desc: analysis.style_image_desc || null,
          watermark_text: watermarkText.trim() || null,
          watermark_type: watermarkText.trim() ? watermarkType || null : null,
        }),
      });
      if (!res.ok) throw new Error(await res.text());
      const ch = await res.json();

      // Attach the reference thumbnail as the channel's style image
      if (analysis.thumbnail_base64) {
        try {
          const bin = atob(analysis.thumbnail_base64);
          const bytes = new Uint8Array(bin.length);
          for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
          const ext = analysis.thumbnail_mime.includes("png") ? "png" : "jpg";
          const fd = new FormData();
          fd.append(
            "file",
            new File([bytes], `style-ref.${ext}`, { type: analysis.thumbnail_mime })
          );
          await fetch(`${API}/channels/${ch.id}/style-image`, {
            method: "POST",
            body: fd,
          });
        } catch {
          // Non-fatal: style text already saved on the channel
        }
      }
      router.push("/channels");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to create channel");
      setSaving(false);
    }
  };

  const fmtDuration = (s: number | null) =>
    s ? `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}` : "—";

  const lbl = "mb-1 block text-[11px] font-bold uppercase tracking-wide text-slate-500";
  // Input's className replaces its defaults, so include the border here.
  const fieldCls = "rounded-lg border border-gray-300 px-2.5 py-1.5 text-sm";
  const chip = "rounded-full bg-slate-100 px-2 py-0.5 font-semibold text-slate-600";

  return (
    <main className="mx-auto w-full max-w-5xl p-4">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-extrabold tracking-tight text-slate-900">🔗 Clone a channel style</h1>
          <p className="text-xs text-gray-500">
            Analyze a YouTube video&apos;s voice, script and visual style, then prefill a new channel.
            Style inspiration only — content is never copied.
          </p>
        </div>
        <Link href="/channels" className="text-sm font-semibold text-indigo-600 hover:underline">
          ← Channels
        </Link>
      </div>

      {/* URL bar */}
      <div className="rounded-xl border border-gray-100 bg-white p-3 shadow-sm">
        <div className="flex flex-wrap items-center gap-2">
          <Input
            placeholder="Reference YouTube video URL — https://www.youtube.com/watch?v=…"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && url.trim() && !analyzing) analyze();
            }}
            className={`min-w-64 flex-1 ${fieldCls}`}
          />
          <button
            onClick={analyze}
            disabled={analyzing || !url.trim()}
            title="Fetches metadata + transcript and studies the thumbnail. If YouTube blocks the fetch, create the channel normally and paste the transcript there."
            className="rounded-lg bg-gradient-to-r from-indigo-500 to-violet-500 px-4 py-2 text-sm font-bold text-white shadow-md shadow-indigo-500/25 transition hover:opacity-90 disabled:opacity-50"
          >
            {analyzing ? "Analyzing… (~30s)" : "🔍 Analyze"}
          </button>
          {analysis && (
            <button
              type="button"
              onClick={() => {
                setAnalysis(null);
                setUrl("");
              }}
              className="rounded-lg border px-3 py-2 text-sm font-semibold text-slate-600 hover:bg-gray-50"
            >
              Start over
            </button>
          )}
        </div>
        {error && <p className="mt-2 rounded-lg bg-red-50 px-3 py-1.5 text-sm text-red-600">{error}</p>}
      </div>

      {analysis && (
        <div className="mt-3 grid gap-3 lg:grid-cols-5">
          {/* Left: what we found */}
          <aside className="space-y-3 lg:col-span-2">
            <div className="overflow-hidden rounded-xl border border-gray-100 bg-white shadow-sm">
              {analysis.thumbnail_base64 && (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={`data:${analysis.thumbnail_mime};base64,${analysis.thumbnail_base64}`}
                  alt=""
                  className="aspect-video w-full object-cover"
                />
              )}
              <div className="space-y-2 p-3">
                <p className="text-[11px] font-bold uppercase tracking-wide text-indigo-500">
                  Reference · {analysis.channel_name}
                </p>
                <h2 className="text-sm font-extrabold leading-snug text-slate-900">{analysis.title}</h2>
                <div className="flex flex-wrap gap-1 text-[11px]">
                  <span className={chip}>⏱ {fmtDuration(analysis.duration_seconds)}</span>
                  <span className={chip}>🎙 ~{analysis.stats.wpm ?? "—"} WPM</span>
                  <span className={chip}>{analysis.stats.word_count} words</span>
                  <span className={chip}>~{analysis.stats.median_sentence_words ?? "—"} w/sentence</span>
                  <span className="rounded-full bg-indigo-50 px-2 py-0.5 font-semibold text-indigo-700">
                    Suggested: {analysis.suggestion.voice_id} ({analysis.suggestion.tts_pace}×)
                  </span>
                </div>
                {analysis.stats.hook_text && (
                  <p className="line-clamp-2 text-xs italic text-gray-400" title={analysis.stats.hook_text}>
                    “{analysis.stats.hook_text}”
                  </p>
                )}
                {analysis.style_image_desc && (
                  <p
                    className="line-clamp-4 rounded-lg bg-indigo-50 px-2.5 py-1.5 text-[11px] leading-relaxed text-indigo-800"
                    title={analysis.style_image_desc}
                  >
                    🎨 {analysis.style_image_desc}
                  </p>
                )}
              </div>
            </div>

            {analysis.warnings && analysis.warnings.length > 0 && (
              <div className="space-y-1 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
                {analysis.warnings.map((w, i) => (
                  <p key={i}>⚠️ {w}</p>
                ))}
                <p>Tip: on YouTube click ⋯ → Open transcript, copy all, then paste it into the transcript box.</p>
              </div>
            )}
          </aside>

          {/* Right: the new channel */}
          <form
            onSubmit={createFromClone}
            className="space-y-2.5 rounded-xl border border-gray-100 bg-white p-3 shadow-sm lg:col-span-3"
          >
            <h2 className="text-sm font-extrabold text-slate-900">
              Your new channel <span className="font-medium text-gray-400">· edit anything</span>
            </h2>

            <div>
              <label className={lbl}>Channel name</label>
              <Input
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
                placeholder="Name your own channel"
                className={`w-full ${fieldCls}`}
              />
            </div>

            <div className="grid gap-2 sm:grid-cols-2">
              <div>
                <label className={lbl}>Language</label>
                <select className={selectClass} value={language} onChange={(e) => setLanguage(e.target.value)}>
                  <option value="te-IN">Telugu (te-IN)</option>
                  <option value="en-IN">English — India (en-IN)</option>
                  <option value="en-US">English — US (en-US)</option>
                  <option value="hi-IN">Hindi (hi-IN)</option>
                </select>
              </div>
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
                <label className={lbl}>Voice</label>
                <VoiceSelect model={ttsModel} value={voiceId} onChange={setVoiceId} />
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
              <div>
                <label className={lbl}>Watermark text</label>
                <Input
                  value={watermarkText}
                  onChange={(e) => setWatermarkText(e.target.value)}
                  placeholder="@YourChannel"
                  className={`w-full ${fieldCls}`}
                />
              </div>
              <div>
                <label className={lbl}>Watermark style</label>
                <select
                  className={selectClass}
                  value={watermarkType}
                  onChange={(e) => setWatermarkType(e.target.value)}
                >
                  <option value="">Off</option>
                  <option value="static">Static (fixed)</option>
                  <option value="motion">Motion (drifting)</option>
                </select>
              </div>
            </div>

            <div>
              <label className={lbl}>Style prompt</label>
              <textarea
                className="w-full rounded-lg border border-gray-300 px-2.5 py-1.5 text-sm"
                rows={3}
                value={stylePrompt}
                onChange={(e) => setStylePrompt(e.target.value)}
              />
            </div>

            <div>
              <label className={lbl}>
                Reference transcript{" "}
                <span className="font-normal normal-case tracking-normal text-gray-400">
                  · {transcript.length} chars — style only, never copied
                </span>
              </label>
              <textarea
                className="w-full rounded-lg border border-gray-300 px-2.5 py-1.5 text-sm"
                rows={4}
                value={transcript}
                onChange={(e) => setTranscript(e.target.value)}
              />
            </div>

            <div className="flex justify-end">
              <button
                type="submit"
                disabled={saving || !name.trim()}
                className="rounded-lg bg-gradient-to-r from-indigo-500 to-violet-500 px-4 py-2 text-sm font-bold text-white shadow-md shadow-indigo-500/25 transition hover:opacity-90 disabled:opacity-50"
              >
                {saving ? "Creating…" : "🎬 Create channel from style"}
              </button>
            </div>
          </form>
        </div>
      )}
    </main>
  );
}
