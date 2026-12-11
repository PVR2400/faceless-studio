"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Button, Input } from "../../components/ui";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

type Channel = {
  id: number;
  name: string;
  language: string;
  tts_provider: string;
  voice_id?: string | null;
  style_prompt: string;
};

const selectClass = "w-full rounded-md border border-gray-300 p-2";

export default function ChannelsPage() {
  const [channels, setChannels] = useState<Channel[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const [name, setName] = useState("");
  const [language, setLanguage] = useState("te-IN");
  const [ttsProvider, setTtsProvider] = useState("sarvam");
  const [voiceId, setVoiceId] = useState("");
  const [stylePrompt, setStylePrompt] = useState("");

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

  const [voiceDrafts, setVoiceDrafts] = useState<Record<number, string>>({});

  const saveVoice = async (ch: Channel) => {
    const res = await fetch(`${API}/channels/${ch.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        voice_id: voiceDrafts[ch.id] ?? ch.voice_id ?? "",
      }),
    });
    if (res.ok) {
      await load();
    } else {
      setError(`Save failed (${res.status})`);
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
          onChange={(e) => setLanguage(e.target.value)}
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
          <option value="sarvam">Sarvam (Telugu voice)</option>
          <option value="elevenlabs">ElevenLabs (English voice)</option>
        </select>
        <Input
          placeholder="Voice ID (optional, e.g. ananya)"
          value={voiceId}
          onChange={(e) => setVoiceId(e.target.value)}
        />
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
            <div
              key={ch.id}
              className="rounded-lg border bg-white p-4 shadow-sm"
            >
              <div className="flex items-center justify-between">
                <h3 className="font-medium">{ch.name}</h3>
                <span className="text-sm text-gray-500">
                  {ch.language} · {ch.tts_provider}
                  {ch.voice_id ? ` · ${ch.voice_id}` : ""}
                </span>
              </div>
              {ch.style_prompt && (
                <p className="mt-1 text-sm text-gray-500">{ch.style_prompt}</p>
              )}
              <div className="mt-3 flex items-center gap-2">
                <label className="text-sm text-gray-500">Voice:</label>
                <input
                  className="flex-1 rounded-md border border-gray-300 p-2"
                  value={voiceDrafts[ch.id] ?? ch.voice_id ?? ""}
                  placeholder="shubh"
                  onChange={(e) =>
                    setVoiceDrafts((prev) => ({
                      ...prev,
                      [ch.id]: e.target.value,
                    }))
                  }
                />
                <button
                  onClick={() => saveVoice(ch)}
                  className="rounded-md border px-3 py-2 text-sm hover:bg-gray-100"
                >
                  Save voice
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
