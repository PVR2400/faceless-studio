"use client";

import { useEffect, useState } from "react";
import Link from "next/link";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

type Video = {
  id: number;
  topic: string;
  status: string;
  title?: string | null;
  created_at?: string | null;
};

const STATUS_STYLES: Record<string, string> = {
  draft: "bg-gray-100 text-gray-700",
  scripting: "bg-yellow-100 text-yellow-800",
  scripted: "bg-blue-100 text-blue-800",
  voicing: "bg-yellow-100 text-yellow-800",
  voiced: "bg-blue-100 text-blue-800",
  visuals_ready: "bg-indigo-100 text-indigo-800",
  rendering: "bg-yellow-100 text-yellow-800",
  rendered: "bg-green-100 text-green-800",
  failed: "bg-red-100 text-red-800",
};

export default function VideosPage() {
  const [videos, setVideos] = useState<Video[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetch(`${API}/videos`)
      .then((r) => {
        if (!r.ok) throw new Error(`API error ${r.status}`);
        return r.json();
      })
      .then(setVideos)
      .catch((e) =>
        setError(e instanceof Error ? e.message : "Failed to load videos")
      )
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="mx-auto max-w-5xl p-6">
      <div className="mb-6 flex items-center justify-between">
        <h1 className="text-2xl font-bold">Videos</h1>
        <div className="flex gap-2">
          <Link
            href="/dashboard"
            className="rounded-md border px-4 py-2 hover:bg-gray-100"
          >
            Dashboard
          </Link>
          <Link
            href="/videos/new"
            className="rounded-md bg-blue-600 px-4 py-2 text-white hover:bg-blue-700"
          >
            New video
          </Link>
        </div>
      </div>

      {error && <p className="mb-4 text-sm text-red-600">{error}</p>}

      {loading ? (
        <p>Loading…</p>
      ) : videos.length === 0 ? (
        <div className="rounded-lg border bg-white p-8 text-center text-gray-500">
          <p>No videos yet</p>
          <p className="mt-2">
            <Link href="/videos/new" className="text-blue-600 underline">
              Create your first video
            </Link>
          </p>
        </div>
      ) : (
        <div className="overflow-hidden rounded-lg border bg-white">
          {videos.map((v) => (
            <Link
              key={v.id}
              href={`/videos/${v.id}`}
              className="flex items-center justify-between border-b px-4 py-3 last:border-b-0 hover:bg-gray-50"
            >
              <div>
                <p className="font-medium">{v.title || v.topic}</p>
                <p className="text-sm text-gray-500">
                  {v.topic}
                  {v.created_at
                    ? ` · ${new Date(v.created_at).toLocaleDateString()}`
                    : ""}
                </p>
              </div>
              <span
                className={`rounded-full px-3 py-1 text-xs font-medium ${
                  STATUS_STYLES[v.status] || "bg-gray-100 text-gray-700"
                }`}
              >
                {v.status}
              </span>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
