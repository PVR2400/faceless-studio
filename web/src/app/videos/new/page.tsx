"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Button, Input } from "../../../components/ui";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

type Channel = { id: number; name: string; language: string };

export default function NewVideoPage() {
  const router = useRouter();
  const [channels, setChannels] = useState<Channel[]>([]);
  const [channelId, setChannelId] = useState("");
  const [topic, setTopic] = useState("");
  const [targetWords, setTargetWords] = useState(1500);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    fetch(`${API}/channels`)
      .then((r) => (r.ok ? r.json() : []))
      .then((chs: Channel[]) => {
        setChannels(chs);
        if (chs.length > 0) setChannelId(String(chs[0].id));
      })
      .catch(() => setError("Could not load channels"));
  }, []);

  const submit = async (ev: React.FormEvent) => {
    ev.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const res = await fetch(`${API}/videos`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          channel_id: Number(channelId),
          topic,
          target_words: Number(targetWords),
        }),
      });
      if (!res.ok) throw new Error(await res.text());
      const v = await res.json();
      router.push(`/videos/${v.id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to create video");
      setSaving(false);
    }
  };

  return (
    <div className="mx-auto max-w-2xl p-6">
      <div className="mb-6 flex items-center justify-between">
        <h1 className="text-2xl font-bold">New video</h1>
        <Link href="/videos" className="text-blue-600 underline">
          ← Videos
        </Link>
      </div>

      {channels.length === 0 ? (
        <div className="rounded-lg border bg-white p-8 text-center text-gray-500">
          <p>You need a channel first.</p>
          <p className="mt-2">
            <Link href="/channels" className="text-blue-600 underline">
              Create a channel
            </Link>
          </p>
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
          <label className="block text-sm font-medium">Topic</label>
          <textarea
            className="w-full rounded-md border border-gray-300 p-2"
            rows={3}
            placeholder="What should this video be about?"
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            required
          />
          <label className="block text-sm font-medium">Target words</label>
          <Input
            type="number"
            min={200}
            max={6000}
            step={100}
            value={targetWords}
            onChange={(e) => setTargetWords(Number(e.target.value))}
          />
          <Button type="submit" disabled={saving}>
            {saving ? "Creating…" : "Create video & generate script"}
          </Button>
        </form>
      )}
    </div>
  );
}
