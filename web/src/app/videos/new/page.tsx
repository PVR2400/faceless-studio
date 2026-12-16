"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Button, Input } from "../../../components/ui";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

type Channel = {
  id: number;
  name: string;
  language: string;
  visual_style_prompt?: string | null;
  style_image_desc?: string | null;
};

const LANGUAGE_NAMES: Record<string, string> = {
  "te-IN": "Telugu",
  "en-IN": "English",
  "en-US": "English",
  en: "English",
  te: "Telugu",
};

function claudePrompt(
  languageName: string,
  minutes: number = 10,
  channelStyle: string = "",
  styleImageDesc: string = ""
) {
  const totalWords = Math.round((Number(minutes) || 10) * 130);
  const rules = [
    `- Write the narration in ${languageName}. Write the visual prompts in English.`,
    `- Total length: about ${totalWords} words of narration in total (roughly ${minutes} minutes when spoken).`,
    `- Split it into scenes of about 35-45 narration words each (roughly 20 seconds per scene).`,
    `- Start with a strong hook in Scene 1. Short, clear sentences. Documentary tone.`,
    `- Visual consistency (VERY IMPORTANT — every scene must look like frames from ONE film):`,
    `  * First choose ONE shared style recipe for the whole video (era + colour palette + lighting + medium, e.g. "sepia-toned photorealistic historical reenactment, soft morning light, muted earthy palette, 35mm film grain") and repeat those EXACT style words at the end of EVERY visual prompt.`,
    `  * Repeat the key subjects, place names and people VERBATIM in every visual prompt they appear in (identical wording each time, never synonyms) so they stay consistent across scenes.`,
    `  * Each visual prompt = ONE concrete moment: specific subject + action + setting + era + lighting detail. Photorealistic, cinematic, historically accurate, no text, no watermarks.`,
  ];
  const lock = (channelStyle || "").trim();
  const desc = (styleImageDesc || "").trim();
  if (lock) {
    rules.push(
      `  * Use this channel visual style in EVERY visual prompt, word for word: "${lock}"`
    );
  } else if (desc) {
    rules.push(
      `  * Match this reference look in EVERY visual prompt: ${desc.slice(0, 600)}`
    );
  }
  rules.push(`- No financial or medical advice.`);
  return `Write a YouTube documentary narration script about: <paste your topic here>

Rules:
${rules.join("\n")}

Reply in EXACTLY this format and nothing else:

Scene 1
Narration: <narration text for scene 1>
Visual prompt: <one-line English image/video prompt for scene 1>

Scene 2
Narration: <narration text for scene 2>
Visual prompt: <one-line English image/video prompt for scene 2>`;
}

export default function NewVideoPage() {
  const router = useRouter();
  const [channels, setChannels] = useState<Channel[]>([]);
  const [loadingChannels, setLoadingChannels] = useState(true);
  const [channelId, setChannelId] = useState("");
  const [mode, setMode] = useState<"auto" | "manual">("auto");
  const [topic, setTopic] = useState("");
  const [targetMinutes, setTargetMinutes] = useState(12);
  // Manual fields
  const [mTitle, setMTitle] = useState("");
  const [mMinutes, setMMinutes] = useState(10);
  const [mScript, setMScript] = useState("");
  const [mDescription, setMDescription] = useState("");
  const [mTags, setMTags] = useState("");
  const [wordsPerScene, setWordsPerScene] = useState(40);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const loadChannels = useCallback(async () => {
    setLoadingChannels(true);
    setError(null);
    try {
      const res = await fetch(`${API}/channels`);
      if (!res.ok) throw new Error(`API error ${res.status}`);
      const chs: Channel[] = await res.json();
      setChannels(chs);
      const paramId = Number(new URLSearchParams(window.location.search).get("channel_id"));
      if (paramId && chs.some((c) => c.id === paramId)) setChannelId(String(paramId));
      else if (chs.length > 0) setChannelId(String(chs[0].id));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load channels");
    } finally {
      setLoadingChannels(false);
    }
  }, []);

  useEffect(() => {
    loadChannels();
  }, [loadChannels]);

  const selectedChannel = channels.find((c) => String(c.id) === channelId);
  const languageName = LANGUAGE_NAMES[selectedChannel?.language || ""] || selectedChannel?.language || "English";

  const preview = useMemo(() => {
    const words = mScript.trim() ? mScript.trim().split(/\s+/).filter(Boolean) : [];
    const headings = (mScript.match(/scene\s*\d+/gi) || []).length;
    const narrationLabels = (mScript.match(/narration\s*:/gi) || []).length;
    const isSceneFormat = headings > 0 || narrationLabels > 0;
    const scenes = isSceneFormat
      ? headings || narrationLabels
      : words.length
        ? Math.max(1, Math.ceil(words.length / wordsPerScene))
        : 0;
    const secs = Math.round((words.length / 130) * 60);
    const duration = `${Math.floor(secs / 60)}:${String(secs % 60).padStart(2, "0")}`;
    return { wordCount: words.length, isSceneFormat, scenes, duration };
  }, [mScript, wordsPerScene]);

  // ~130 spoken words per minute at pace 1.0 (documentary narration pace).
  const autoWords = Math.round((Number(targetMinutes) || 12) * 130);
  const manualTargetWords = Math.round((Number(mMinutes) || 10) * 130);

  const copyClaudePrompt = async () => {
    const text = claudePrompt(
      languageName,
      Number(mMinutes) || 10,
      selectedChannel?.visual_style_prompt || "",
      selectedChannel?.style_image_desc || ""
    );
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      const ta = document.createElement("textarea");
      ta.value = text;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      document.body.removeChild(ta);
    }
    setCopied(true);
    setTimeout(() => setCopied(false), 2500);
  };

  const errText = async (res: Response, fallback: string) => {
    try {
      const b = await res.json();
      if (b?.detail) return String(b.detail);
    } catch {}
    return fallback;
  };

  const submit = async (ev: React.FormEvent) => {
    ev.preventDefault();
    setSaving(true);
    setError(null);
    try {
      if (mode === "auto") {
        const res = await fetch(`${API}/videos`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            channel_id: Number(channelId),
            topic,
            target_words: Math.round((Number(targetMinutes) || 12) * 130),
          }),
        });
        if (!res.ok) throw new Error(await errText(res, `Create failed (${res.status})`));
        const v = await res.json();
        router.push(`/videos/${v.id}`);
      } else {
        if (!mTitle.trim()) throw new Error("Please give the video a title (any working title is fine).");
        if (preview.wordCount < 20)
          throw new Error("Script is too short — paste at least about 20 words of narration.");
        const res = await fetch(`${API}/videos/manual`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            channel_id: Number(channelId),
            title: mTitle.trim(),
            description: mDescription.trim() || null,
            tags: mTags.split(",").map((t) => t.trim()).filter(Boolean),
            script: mScript,
            words_per_scene: Number(wordsPerScene),
          }),
        });
        if (!res.ok) throw new Error(await errText(res, `Create failed (${res.status})`));
        const v = await res.json();
        // Script is already ready — land straight on Scenes to generate voice + visuals.
        router.push(`/videos/${v.id}?tab=scenes`);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to create video");
      setSaving(false);
    }
  };

  const modeBtn = (active: boolean) =>
    `rounded-xl border px-4 py-3 text-left transition ${
      active
        ? "border-indigo-500 bg-indigo-50 ring-2 ring-indigo-200"
        : "border-gray-300 bg-white hover:border-indigo-300"
    }`;

  return (
    <div className="mx-auto max-w-2xl p-6">
      <div className="mb-6 flex items-center justify-between">
        <h1 className="text-2xl font-bold">New video</h1>
        <Link href="/videos" className="text-blue-600 underline">
          ← Videos
        </Link>
      </div>

      {loadingChannels ? (
        <p>Loading channels…</p>
      ) : channels.length === 0 ? (
        <div className="rounded-lg border bg-white p-8 text-center text-gray-500">
          <p>You need a channel first.</p>
          {error && <p className="mt-2 text-sm text-red-600">{error}</p>}
          <div className="mt-3 flex justify-center gap-2">
            <button
              onClick={loadChannels}
              className="rounded-md border px-4 py-2 text-sm hover:bg-gray-100"
            >
              Retry
            </button>
            <Link
              href="/channels"
              className="rounded-md bg-blue-600 px-4 py-2 text-sm text-white hover:bg-blue-700"
            >
              Create a channel
            </Link>
          </div>
        </div>
      ) : (
        <form
          onSubmit={submit}
          className="space-y-3 rounded-lg border bg-white p-4 shadow-sm"
        >
          {error && <p className="text-sm text-red-600">{error}</p>}
          <label className="block text-sm font-medium">Channel</label>
          <select
            className="w-full rounded-md border border-gray-300 p-2"
            value={channelId}
            onChange={(e) => setChannelId(e.target.value)}
            required
          >
            {channels.map((ch) => (
              <option key={ch.id} value={ch.id}>
                {ch.name} ({ch.language})
              </option>
            ))}
          </select>
          <p className="-mt-2 text-xs text-gray-400">
            Voice, language, watermark and music defaults come from the channel.
          </p>

          <label className="block text-sm font-medium">How should the script be created?</label>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            <button type="button" onClick={() => setMode("auto")} className={modeBtn(mode === "auto")}>
              <span className="block text-sm font-bold">🤖 Automated</span>
              <span className="mt-0.5 block text-xs text-gray-500">
                Claude writes the script + scenes from your topic (uses API credits).
              </span>
            </button>
            <button type="button" onClick={() => setMode("manual")} className={modeBtn(mode === "manual")}>
              <span className="block text-sm font-bold">✍️ Manual</span>
              <span className="mt-0.5 block text-xs text-gray-500">
                Paste your own script — scenes created instantly, no API credits.
              </span>
            </button>
          </div>

          {mode === "auto" ? (
            <>
              <label className="block text-sm font-medium">Topic</label>
              <textarea
                className="w-full rounded-md border border-gray-300 p-2"
                rows={3}
                placeholder="What should this video be about?"
                value={topic}
                onChange={(e) => setTopic(e.target.value)}
                required
              />
              <label className="block text-sm font-medium">Target duration (minutes)</label>
              <Input
                type="number"
                min={1}
                max={30}
                step={0.5}
                value={targetMinutes}
                onChange={(e) => setTargetMinutes(Number(e.target.value))}
              />
              <div className="flex flex-wrap gap-1.5">
                {[5, 8, 10, 12, 15, 20].map((m) => (
                  <button
                    type="button"
                    key={m}
                    onClick={() => setTargetMinutes(m)}
                    className={`rounded-full border px-2.5 py-1 text-xs font-semibold ${
                      Number(targetMinutes) === m
                        ? "border-indigo-500 bg-indigo-50 text-indigo-700"
                        : "border-gray-300 hover:border-indigo-300"
                    }`}
                  >
                    {m} min
                  </button>
                ))}
              </div>
              <p className="-mt-1 text-xs text-gray-400">
                ≈ {autoWords} words of narration · ≈ {Math.round(autoWords / 20)} scenes
                (converted internally at ~130 words per spoken minute)
              </p>
            </>
          ) : (
            <>
              <label className="block text-sm font-medium">Title</label>
              <Input
                placeholder="Working title — you can generate a viral/SEO title later in the editor"
                value={mTitle}
                onChange={(e) => setMTitle(e.target.value)}
              />
              <label className="block text-sm font-medium">Target duration (minutes)</label>
              <Input
                type="number"
                min={1}
                max={30}
                step={1}
                value={mMinutes}
                onChange={(e) => setMMinutes(Number(e.target.value))}
              />
              <p className="-mt-2 text-xs text-gray-400">
                Goes into the copied Claude prompt below (“about {manualTargetWords} words
                total”), and your pasted script is compared against it as you type.
              </p>

              <div className="rounded-xl border border-indigo-100 bg-indigo-50/70 p-3 text-sm text-indigo-900">
                <p className="font-bold">💡 How to get a script (free — no API)</p>
                <ol className="mt-1 list-decimal space-y-0.5 pl-5 text-indigo-800">
                  <li>Open the <b>Claude app</b> you already use.</li>
                  <li>Tap below to copy our ready prompt, paste it there with your topic — or paste your own draft text and ask Claude to split it into scenes in that format.</li>
                  <li>Copy Claude&apos;s reply and paste it into the script box below.</li>
                </ol>
                <p className="mt-1 text-xs text-indigo-700/80">
                  Plain text (written by you or copied from anywhere) also works — it will be split into scenes automatically.
                </p>
                <button
                  type="button"
                  onClick={copyClaudePrompt}
                  className="mt-2 rounded-lg bg-gradient-to-r from-indigo-500 to-violet-500 px-3 py-1.5 text-sm font-bold text-white shadow-sm transition hover:opacity-90"
                >
                  {copied ? "Copied ✓ — paste it in Claude app" : "📋 Copy prompt for Claude app"}
                </button>
              </div>

              <label className="block text-sm font-medium">Your script</label>
              <textarea
                className="w-full rounded-md border border-gray-300 p-2 font-mono text-sm"
                rows={12}
                placeholder={
                  "Paste here, either:\n• Claude format — Scene 1 / Narration: … / Visual prompt: …\n• Or a plain script — full narration text, we split it into scenes."
                }
                value={mScript}
                onChange={(e) => setMScript(e.target.value)}
              />
              {preview.wordCount > 0 ? (
                <p className="text-xs font-semibold text-gray-600">
                  ≈ {preview.scenes} scene{preview.scenes === 1 ? "" : "s"} · {preview.wordCount} words · ≈{" "}
                  {preview.duration} video · target {Number(mMinutes) || 10}:00
                  {preview.wordCount < manualTargetWords * 0.85 ? (
                    <span className="ml-1 text-amber-600">
                      (short — aim for ≈{manualTargetWords} words)
                    </span>
                  ) : preview.wordCount > manualTargetWords * 1.15 ? (
                    <span className="ml-1 text-amber-600">
                      (long — aim for ≈{manualTargetWords} words)
                    </span>
                  ) : (
                    <span className="ml-1 text-green-600">✓ on target</span>
                  )}
                  {preview.isSceneFormat ? (
                    <span className="ml-2 rounded-full bg-green-100 px-2 py-0.5 text-green-800">
                      Scene format detected — used as-is
                    </span>
                  ) : (
                    <span className="ml-2 rounded-full bg-gray-100 px-2 py-0.5 text-gray-600">
                      Plain script — auto-split into scenes
                    </span>
                  )}
                </p>
              ) : (
                <p className="text-xs text-gray-400">
                  Tip: for a 10-minute video, about 1,200–1,400 words.
                </p>
              )}

              <p className="-mt-1 text-xs text-gray-400">
                ℹ️ If this channel has intro/subscribe notes saved, they are added
                automatically as the first, middle and last scenes — don&apos;t paste them yourself.
                After creating, you&apos;ll land on the Scenes tab to generate voice + visuals.
              </p>
              <label className="block text-sm font-medium">Words per scene (plain scripts only)</label>
              <select
                className="w-full rounded-md border border-gray-300 p-2"
                value={wordsPerScene}
                onChange={(e) => setWordsPerScene(Number(e.target.value))}
                disabled={preview.isSceneFormat}
              >
                <option value={25}>25 words — short scenes (≈12 sec)</option>
                <option value={30}>30 words (≈15 sec)</option>
                <option value={40}>40 words — documentary standard (≈20 sec)</option>
                <option value={50}>50 words — longer scenes (≈25 sec)</option>
                <option value={60}>60 words (≈30 sec)</option>
              </select>

              <details className="rounded-lg border border-gray-200 p-3">
                <summary className="cursor-pointer text-sm font-medium">
                  Description &amp; tags <span className="font-normal text-gray-400">(optional — or generate later in the editor)</span>
                </summary>
                <div className="mt-2 space-y-2">
                  <label className="block text-sm font-medium">Description</label>
                  <textarea
                    className="w-full rounded-md border border-gray-300 p-2"
                    rows={4}
                    placeholder="Paste a description (with hashtags) if you have one..."
                    value={mDescription}
                    onChange={(e) => setMDescription(e.target.value)}
                  />
                  <label className="block text-sm font-medium">Tags (comma-separated)</label>
                  <Input
                    placeholder="documentary, history, explainer"
                    value={mTags}
                    onChange={(e) => setMTags(e.target.value)}
                  />
                </div>
              </details>
            </>
          )}

          <Button type="submit" disabled={saving}>
            {saving
              ? "Creating…"
              : mode === "auto"
                ? "Create video & generate script"
                : "Create video with my script"}
          </Button>
        </form>
      )}
    </div>
  );
}
