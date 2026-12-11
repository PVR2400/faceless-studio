"use client";

import { useState, useEffect } from "react";

export default function DashboardPage() {
  const [channels, setChannels] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetch("/api/channels")
      .then((r) => r.json())
      .then(setChannels)
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <p>Loading...</p>;

  return (
    <div className="bg-gray-50 min-h-screen p-4">
      <h1 className="text-2xl font-bold mb-4">Dashboard</h1>
      <p className="text-muted-foreground mb-6">Welcome to Faceless Studio</p>
      <div className="grid gap-4 sm:grid-cols-2 md:grid-cols-3">
        {channels.length === 0 && (
          <div className="col-span-full text-center py-8 text-muted-foreground">
            <p>No channels yet</p>
            <p className="mt-2">Create your first channel to get started</p>
          </div>
        )}
        {channels.map((ch) => (
          <div
            key={ch.id}
            className="bg-white p-4 rounded-lg shadow-sm border"
          >
            <h3 className="font-medium">{ch.name}</h3>
            <p className="text-sm text-muted-foreground">
              Language: {ch.language} | Provider: {ch.tts_provider}
            </p>
          </div>
        ))}
      </div>
    </div>
  );
}