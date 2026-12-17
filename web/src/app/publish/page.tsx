"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

type Channel = { id: number; name: string; language: string };

type Connection = {
  id: number;
  channel_id: number;
  platform: string;
  external_id?: string | null;
  display_name?: string | null;
  has_refresh_token: boolean;
  can_upload_captions?: boolean;
};

export default function PublishPage() {
  const [channels, setChannels] = useState<Channel[]>([]);
  const [connections, setConnections] = useState<Connection[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [banner, setBanner] = useState<string | null>(null);
  const [busyChannel, setBusyChannel] = useState<number | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [chRes, connRes] = await Promise.all([
        fetch(`${API}/channels`, { cache: "no-store" }),
        fetch(`${API}/publish/connections`, { cache: "no-store" }),
      ]);
      if (chRes.ok) setChannels(await chRes.json());
      if (connRes.ok) setConnections(await connRes.json());
    } catch {
      setError("Could not load channels/connections (API unreachable)");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
    const params = new URLSearchParams(window.location.search);
    const connected = params.get("connected");
    const err = params.get("error");
    if (connected) setBanner(`✓ YouTube connected for channel #${connected}. Publish from any video's Output tab.`);
    if (err) setBanner(`Connection failed: ${err}`);
    if (connected || err) window.history.replaceState({}, "", "/publish");
  }, [load]);

  const connFor = (channelId: number, platform: string) =>
    connections.find((c) => c.channel_id === channelId && c.platform === platform);

  const connectYouTube = async (channelId: number) => {
    setError(null);
    setBusyChannel(channelId);
    try {
      const res = await fetch(`${API}/publish/youtube/auth-url?channel_id=${channelId}`);
      if (!res.ok) {
        const b = await res.json().catch(() => ({}));
        throw new Error(b?.detail || `Could not start YouTube connect (${res.status})`);
      }
      const data = await res.json();
      window.location.href = data.url;
    } catch (e) {
      setError(e instanceof Error ? e.message : "Connect failed");
      setBusyChannel(null);
    }
  };

  const disconnect = async (connId: number) => {
    if (!confirm("Disconnect this platform account? Future publishes will need reconnecting.")) return;
    const res = await fetch(`${API}/publish/connections/${connId}`, { method: "DELETE" });
    if (res.ok) await load();
    else setError(`Disconnect failed (${res.status})`);
  };

  return (
    <div className="mx-auto max-w-6xl p-6">
      <h1 className="text-2xl font-bold">🚀 Publish</h1>
      <p className="mt-1 max-w-2xl text-sm text-gray-500">
        Connect each channel to YouTube once, then publish the finished 16:9 video straight from
        its Output tab. Social shots (Shorts/Reels parts) download from the video page for manual
        upload — with 1 video/day across 5 channels we stay inside YouTube&apos;s default API quota.
      </p>

      {banner && (
        <p className="mt-3 rounded-lg bg-indigo-50 px-3 py-2 text-sm font-semibold text-indigo-800">
          {banner}
        </p>
      )}
      {error && (
        <p className="mt-3 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600">{error}</p>
      )}

      {loading ? (
        <p className="mt-6 text-gray-500">Loading channels…</p>
      ) : channels.length === 0 ? (
        <div className="mt-6 rounded-lg border bg-white p-8 text-center text-gray-500">
          <p>No channels yet.</p>
          <Link href="/channels" className="mt-2 inline-block text-blue-600 underline">
            Create your first channel
          </Link>
        </div>
      ) : (
        <div className="mt-4 space-y-3">
          {channels.map((ch) => {
            const yt = connFor(ch.id, "youtube");
            const fb = connFor(ch.id, "facebook");
            const ig = connFor(ch.id, "instagram");
            return (
              <div key={ch.id} className="rounded-xl border bg-white p-4 shadow-sm">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="font-bold">
                    {ch.name} <span className="text-sm font-normal text-gray-400">({ch.language})</span>
                  </p>
                  <Link href={`/videos/new`} className="text-sm text-blue-600 underline">
                    + New video
                  </Link>
                </div>
                <div className="mt-3 grid grid-cols-1 gap-2 md:grid-cols-3">
                  {/* YouTube */}
                  <div className="rounded-lg border border-gray-200 p-3">
                    <div className="flex items-center gap-2">
                      <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-red-600 text-sm text-white shadow-sm">▶</span>
                      <p className="text-sm font-extrabold text-slate-800">YouTube</p>
                    </div>
                    {yt ? (
                      <>
                        <p className="mt-1 text-sm text-gray-600">
                          Connected: <b>{yt.display_name || yt.external_id}</b>
                        </p>
                        {yt.can_upload_captions === false && (
                          <p className="mt-1 text-xs font-semibold text-amber-600">
                            Reconnect once to allow subtitle (caption) uploads.
                          </p>
                        )}
                        <div className="mt-2 flex flex-wrap gap-2">
                          <button
                            onClick={() => connectYouTube(ch.id)}
                            disabled={busyChannel === ch.id}
                            className={`rounded-md px-2.5 py-1 text-xs font-semibold disabled:opacity-50 ${
                              yt.can_upload_captions === false
                                ? "bg-red-600 text-white hover:bg-red-700"
                                : "border border-gray-300 text-slate-600 hover:bg-gray-50"
                            }`}
                            title="Sign in again (refreshes access, e.g. after the 7-day testing-mode expiry)"
                          >
                            {busyChannel === ch.id ? "Redirecting…" : "Reconnect"}
                          </button>
                          <button
                            onClick={() => disconnect(yt.id)}
                            className="rounded-md border border-red-300 px-2.5 py-1 text-xs font-semibold text-red-600 hover:bg-red-50"
                          >
                            Disconnect
                          </button>
                        </div>
                      </>
                    ) : (
                      <>
                        <p className="mt-1 text-xs text-gray-400">
                          Sign in with this channel&apos;s Google account.
                        </p>
                        <button
                          onClick={() => connectYouTube(ch.id)}
                          disabled={busyChannel === ch.id}
                          className="mt-2 rounded-md bg-red-600 px-3 py-1.5 text-sm font-bold text-white hover:bg-red-700 disabled:opacity-50"
                        >
                          {busyChannel === ch.id ? "Redirecting…" : "Connect YouTube"}
                        </button>
                      </>
                    )}
                  </div>
                  {/* Facebook */}
                  <div className="rounded-lg border border-gray-200 p-3 opacity-70">
                    <div className="flex items-center gap-2">
                      <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-600 text-sm font-extrabold text-white shadow-sm">f</span>
                      <p className="text-sm font-extrabold text-slate-800">Facebook</p>
                    </div>
                    {fb ? (
                      <p className="mt-1 text-sm text-gray-600">Connected: <b>{fb.display_name || fb.external_id}</b></p>
                    ) : (
                      <p className="mt-1 text-xs text-gray-400">Coming next phase — Page connect + video/Reel upload.</p>
                    )}
                  </div>
                  {/* Instagram */}
                  <div className="rounded-lg border border-gray-200 p-3 opacity-70">
                    <div className="flex items-center gap-2">
                      <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-fuchsia-500 via-pink-500 to-amber-500 text-sm shadow-sm">📸</span>
                      <p className="text-sm font-extrabold text-slate-800">Instagram</p>
                    </div>
                    {ig ? (
                      <p className="mt-1 text-sm text-gray-600">Connected: <b>{ig.display_name || ig.external_id}</b></p>
                    ) : (
                      <p className="mt-1 text-xs text-gray-400">Coming after Facebook (needs FB Page linked to IG).</p>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      <p className="mt-4 text-xs text-gray-400">
        Note: while Google app verification is pending, YouTube test-mode refresh tokens expire
        every 7 days — if a publish fails with an auth error, just reconnect that channel here.
      </p>
    </div>
  );
}
