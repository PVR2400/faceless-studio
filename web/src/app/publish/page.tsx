"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";

const API = "/backend"; // same-origin proxy: checks login, adds the API key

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
    if (connected) setBanner(`✓ YouTube connected for channel #${connected}. Publish from any video's Publish tab.`);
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

  const soon = "inline-flex items-center gap-1.5 rounded-full bg-gray-50 px-2 py-0.5 text-[11px] font-semibold text-gray-400";

  return (
    <div className="mx-auto w-full max-w-6xl p-4">
      <div className="mb-4">
        <h1 className="text-xl font-extrabold tracking-tight text-slate-900">🚀 Publish</h1>
        <p className="text-xs text-gray-500">
          Connect each channel to YouTube once, then publish from any video&apos;s Publish tab. Shorts/Reels
          parts download from the video page for manual upload.
        </p>
      </div>

      {banner && (
        <p className="mb-3 rounded-lg bg-indigo-50 px-3 py-2 text-sm font-semibold text-indigo-800">{banner}</p>
      )}
      {error && <p className="mb-3 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600">{error}</p>}

      {loading ? (
        <p className="text-gray-500">Loading channels…</p>
      ) : channels.length === 0 ? (
        <div className="rounded-xl border bg-white p-6 text-center text-gray-500">
          <p>No channels yet.</p>
          <Link href="/channels/new" className="mt-2 inline-block font-semibold text-indigo-600 hover:underline">
            ➕ Create your first channel
          </Link>
        </div>
      ) : (
        <div className="overflow-hidden rounded-xl border border-gray-100 bg-white shadow-sm">
          <div className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-3 border-b bg-slate-50 px-4 py-2 text-[10px] font-bold uppercase tracking-wider text-gray-400 md:grid-cols-[minmax(0,1fr)_minmax(0,1.6fr)_auto]">
            <span>Channel</span>
            <span className="hidden md:block">YouTube</span>
            <span className="text-right">Facebook · Instagram</span>
          </div>
          {channels.map((ch) => {
            const yt = connFor(ch.id, "youtube");
            const fb = connFor(ch.id, "facebook");
            const ig = connFor(ch.id, "instagram");
            return (
              <div
                key={ch.id}
                className="grid grid-cols-1 items-center gap-2 border-b border-gray-100 px-4 py-2 last:border-b-0 md:grid-cols-[minmax(0,1fr)_minmax(0,1.6fr)_auto] md:gap-3"
              >
                <div className="min-w-0">
                  <p className="truncate text-base font-extrabold text-slate-900" title={ch.name}>
                    {ch.name}
                  </p>
                  <p className="text-[11px] text-gray-400">{ch.language}</p>
                </div>

                {/* YouTube */}
                <div className="flex min-w-0 flex-wrap items-center gap-2">
                  <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-red-600 text-[11px] text-white">
                    ▶
                  </span>
                  {yt ? (
                    <>
                      <span className="min-w-0 truncate rounded-full bg-green-50 px-2 py-0.5 text-sm font-semibold text-green-700">
                        ✓ {yt.display_name || yt.external_id}
                      </span>
                      {yt.can_upload_captions === false && (
                        <span
                          className="rounded-full bg-amber-50 px-2 py-0.5 text-[11px] font-semibold text-amber-700"
                          title="Reconnect once to allow subtitle (caption) uploads"
                        >
                          ⚠ captions need reconnect
                        </span>
                      )}
                      <button
                        onClick={() => connectYouTube(ch.id)}
                        disabled={busyChannel === ch.id}
                        className={`rounded-md px-2 py-0.5 text-xs font-semibold disabled:opacity-50 ${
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
                        className="rounded-md border border-red-300 px-2 py-0.5 text-xs font-semibold text-red-600 hover:bg-red-50"
                      >
                        Disconnect
                      </button>
                    </>
                  ) : (
                    <button
                      onClick={() => connectYouTube(ch.id)}
                      disabled={busyChannel === ch.id}
                      title="Sign in with this channel's Google account"
                      className="rounded-md bg-red-600 px-2.5 py-1 text-xs font-bold text-white hover:bg-red-700 disabled:opacity-50"
                    >
                      {busyChannel === ch.id ? "Redirecting…" : "Connect YouTube"}
                    </button>
                  )}
                </div>

                {/* Facebook / Instagram */}
                <div className="flex flex-wrap items-center gap-1.5 md:justify-end">
                  <span className={soon} title={fb ? "" : "Coming next phase — Page connect + video/Reel upload"}>
                    <b className="text-blue-600">f</b> {fb ? fb.display_name || fb.external_id : "soon"}
                  </span>
                  <span className={soon} title={ig ? "" : "Coming after Facebook (needs FB Page linked to IG)"}>
                    📸 {ig ? ig.display_name || ig.external_id : "soon"}
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      )}

      <p className="mt-3 text-[11px] text-gray-400">
        While Google app verification is pending, YouTube test-mode tokens expire every 7 days — if a publish fails
        with an auth error, click Reconnect. 1 video/day across 5 channels stays inside the default API quota.
      </p>
    </div>
  );
}
