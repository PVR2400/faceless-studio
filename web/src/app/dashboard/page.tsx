"use client";

import { useEffect, useState } from "react";
import Link from "next/link";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

type Channel = {
  id: number;
  name: string;
  language: string;
  tts_provider: string;
  voice_id?: string | null;
};

export default function DashboardPage() {
  const [channels, setChannels] = useState<Channel[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetch(`${API}/channels`)
      .then((r) => (r.ok ? r.json() : []))
      .then(setChannels)
      .catch(() => setChannels([]))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="mx-auto max-w-5xl p-6">
      <div className="mb-6 flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold">Dashboard</h1>
          <p className="text-gray-500">Welcome to Faceless Studio</p>
        </div>
        <div className="flex gap-2">
          <Link
            href="/videos"
            className="rounded-md border px-4 py-2 hover:bg-gray-100"
          >
            Videos
          </Link>
          <Link
            href="/channels"
            className="rounded-md bg-blue-600 px-4 py-2 text-white hover:bg-blue-700"
          >
            Channels
          </Link>
        </div>
      </div>

      {loading ? (
        <p>Loading…</p>
      ) : channels.length === 0 ? (
        <div className="rounded-lg border bg-white p-8 text-center text-gray-500">
          <p>No channels yet</p>
          <p className="mt-2">
            <Link href="/channels" className="text-blue-600 underline">
              Create your first channel
            </Link>{" "}
            to get started
          </p>
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 md:grid-cols-3">
          {channels.map((ch) => (
            <div
              key={ch.id}
              className="rounded-lg border bg-white p-4 shadow-sm"
            >
              <h3 className="font-medium">{ch.name}</h3>
              <p className="text-sm text-gray-500">
                Language: {ch.language} | Provider: {ch.tts_provider}
                {ch.voice_id ? ` | Voice: ${ch.voice_id}` : ""}
              </p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
