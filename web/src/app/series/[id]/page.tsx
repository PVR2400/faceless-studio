"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { Card, PageHeader, StatusPill } from "../../../components/ui";

const API = "/backend";
const fileUrl = (u?: string | null) => (!u ? "" : u.startsWith("http") ? u : `${API}${u}`);

type Voice = { model: string; id: string; name?: string };
type Character = {
  id: string;
  name: string;
  role: string;
  gender: string;
  age: number;
  look: string;
  personality: string;
  speech_style: string;
  voice: Voice | null;
  portraits: Record<string, string> | null;
};
type Plan = { episode: number; title: string; plot: string; cliffhanger: string };
type JobLite = { type: string; status: string; progress: number | null; error: string | null } | null;
type Ep = {
  id: number;
  episode_no: number | null;
  title: string;
  status: string;
  final_url: string | null;
  thumbnail_url: string | null;
  kind: string;
  job: JobLite;
  talk_clips?: number; // scenes that are lip-synced clips (0 = pictures only)
  visual_notes?: string[]; // slides-job log lines about how the visuals were made
};
type Detail = {
  id: number;
  title: string;
  language: string;
  genres: string[];
  idea: string;
  episode_minutes: number;
  status: string;
  tagline: string;
  logline: string;
  setting: string;
  season_arc: string;
  poster_url: string | null;
  error: string | null;
  characters: Character[];
  weeks: Plan[][];
  places: number;
  episodes: Ep[];
  movies: Ep[];
  setup_job: { status: string; progress: number | null; error: string | null; log: string } | null;
  next_episode: number;
  next_plan: Plan | null;
  summaries: Record<string, string>;
  voices: { id: string; gender: string; name?: string; age?: string; accent?: string }[];
  voice_provider: "sarvam" | "elevenlabs";
  talking: boolean;
  narrator_voice: Voice | null;
  elevenlabs_ready: boolean;
  talking_ready: boolean;
};

const USD_INR = 88;
const voiceLabel = (v: { id: string; gender: string; name?: string; age?: string; accent?: string }) =>
  v.name ? `${v.name} (${[v.gender, v.age, v.accent].filter(Boolean).join(", ")})` : `${v.id} (${v.gender})`;

const MOODS = ["calm", "happy", "angry", "upset"] as const;
const MOOD_ICON: Record<string, string> = { calm: "🙂", happy: "😄", angry: "😠", upset: "😨" };
const ROLE_ICON: Record<string, string> = {
  hero: "🦸",
  heroine: "👸",
  villain: "😈",
  comic: "🤡",
  friend: "🤝",
  parent: "👪",
  elder: "👴",
  kid: "🧒",
  support: "🎭",
};
const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

async function errText(res: Response) {
  const b = await res.json().catch(() => ({}));
  return (b && b.detail) || `Failed (${res.status})`;
}

export default function SeriesDetail() {
  const { id } = useParams<{ id: string }>();
  const [d, setD] = useState<Detail | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [playing, setPlaying] = useState<string | null>(null);
  const audio = useRef<HTMLAudioElement | null>(null);

  const load = useCallback(
    () =>
      fetch(`${API}/series/${id}`, { cache: "no-store" })
        .then(async (r) => {
          if (r.status === 429) return; // Railway edge throttling a poll — keep the last data
          if (!r.ok) throw new Error(await errText(r));
          setD(await r.json());
        })
        .catch((e) => setErr(e instanceof Error ? e.message : String(e))),
    [id],
  );

  useEffect(() => {
    load();
  }, [load]);

  // Poll while anything is in progress.
  const working =
    !!d &&
    (d.status === "planning" ||
      d.setup_job?.status === "queued" ||
      d.setup_job?.status === "running" ||
      [...d.episodes, ...d.movies].some((e) => e.job && (e.job.status === "queued" || e.job.status === "running")));
  useEffect(() => {
    if (!working) return;
    const t = setInterval(load, 6000);
    return () => clearInterval(t);
  }, [working, load]);

  const act = async (key: string, url: string, body?: unknown, method = "POST") => {
    setBusy(key);
    setErr(null);
    try {
      const res = await fetch(`${API}${url}`, {
        method,
        headers: { "Content-Type": "application/json" },
        body: body === undefined ? undefined : JSON.stringify(body),
      });
      if (!res.ok) throw new Error(await errText(res));
      await load();
      return true;
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
      return false;
    } finally {
      setBusy(null);
    }
  };

  const testVoice = async (cid: string) => {
    setPlaying(cid);
    try {
      const res = await fetch(`${API}/series/${id}/characters/${cid}/preview`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      });
      if (!res.ok) throw new Error(await errText(res));
      const b = await res.json();
      audio.current?.pause();
      audio.current = new Audio(`data:${b.content_type};base64,${b.audio_base64}`);
      audio.current.onended = () => setPlaying(null);
      await audio.current.play();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
      setPlaying(null);
    }
  };

  if (!d) {
    return <p className="p-4 text-sm text-slate-500">{err || "Loading…"}</p>;
  }

  const te = d.language !== "en-IN";
  const setupRunning = d.setup_job && (d.setup_job.status === "queued" || d.setup_job.status === "running");
  const lastNo = Math.max(0, ...d.episodes.map((e) => e.episode_no || 0));
  const week = lastNo ? Math.floor((lastNo - 1) / 6) + 1 : 1;
  const weekEps = d.episodes.filter((e) => e.episode_no && Math.floor((e.episode_no - 1) / 6) + 1 === week);
  const weekRendered = weekEps.filter((e) => e.final_url).length;
  const writing = d.episodes.some((e) => e.status === "draft" || e.status === "scripting");

  return (
    <div className="mx-auto max-w-6xl space-y-4">
      <PageHeader
        icon="🎭"
        title={d.title}
        subtitle={`${te ? "తెలుగు" : "English · US/UK"} · ${d.genres.join(" · ")} · ${d.episode_minutes} min episodes`}
        actions={
          <Link href="/series" className="text-sm font-semibold text-slate-500 hover:text-slate-800">
            ← All series
          </Link>
        }
      />

      {err && <div className="rounded-xl bg-rose-50 px-3 py-2 text-sm font-semibold text-rose-700">{err}</div>}

      {/* Poster + story */}
      <Card className="overflow-hidden">
        <div className="grid gap-0 md:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
          <div className="relative aspect-video bg-slate-800">
            {d.poster_url ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={fileUrl(d.poster_url)} alt="" className="h-full w-full object-cover" />
            ) : (
              <div className="flex h-full items-center justify-center text-sm text-white/60">
                {setupRunning ? "🎨 Painting the poster…" : "No poster yet"}
              </div>
            )}
          </div>
          <div className="space-y-2 p-4 text-sm">
            {d.tagline && <div className="text-base font-bold text-rose-700">“{d.tagline}”</div>}
            {d.logline && <p className="text-slate-700">{d.logline}</p>}
            {d.setting && (
              <p className="text-xs text-slate-500">
                <b>Setting:</b> {d.setting}
              </p>
            )}
            {d.season_arc && (
              <details className="text-xs text-slate-600">
                <summary className="cursor-pointer font-semibold">Season arc</summary>
                <p className="mt-1 whitespace-pre-line">{d.season_arc}</p>
              </details>
            )}
            {d.status === "planning" && (
              <div className="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800">
                ⏳ Setting up — writing the story bible, then a poster and 4 mood portraits per character (free pictures
                come one every ~45 s, so ~15–25 min). You can leave this page.
                {d.setup_job?.progress != null && <b> {Math.round(d.setup_job.progress)}%</b>}
              </div>
            )}
            {(d.status === "failed" || d.setup_job?.status === "failed") && (
              <div className="rounded-lg bg-rose-50 px-3 py-2 text-xs text-rose-700">
                ⚠ {d.error || d.setup_job?.error || "Setup failed"}
                <button
                  onClick={() => act("portraits", `/series/${d.id}/portraits`, {})}
                  className="ml-2 font-bold underline"
                >
                  Retry missing pictures
                </button>
              </div>
            )}
          </div>
        </div>
      </Card>

      {/* Acting: voices + talking video */}
      {d.characters.length > 0 && (
        <Card className="space-y-3 p-4">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-lg font-extrabold text-slate-800">🎬 Acting</h2>
            <span className="text-xs text-slate-500">
              How the characters perform. Changes apply to new episodes, or press ♻ Remake on an episode.
            </span>
          </div>
          <div className="grid gap-3 md:grid-cols-2">
            <div className="rounded-xl border border-gray-200 p-3">
              <div className="mb-1 text-sm font-bold text-slate-700">🎙 Voices</div>
              <div className="flex gap-1 rounded-xl bg-slate-100 p-1">
                {(
                  [
                    ["sarvam", "Sarvam", "Cheaper (~₹2.5/min). No laughs or sighs."],
                    ["elevenlabs", "ElevenLabs", "Acts emotions: [laughs], [whispers], [crying], anger… (~₹6/min)"],
                  ] as const
                ).map(([v, label, title]) => (
                  <button
                    key={v}
                    type="button"
                    title={title}
                    disabled={!!busy || (v === "elevenlabs" && !d.elevenlabs_ready)}
                    onClick={() =>
                      v !== d.voice_provider && act("prov", `/series/${d.id}/settings`, { voice_provider: v }, "PATCH")
                    }
                    className={`flex-1 rounded-lg px-3 py-1.5 text-sm font-bold disabled:opacity-50 ${
                      d.voice_provider === v ? "bg-white text-rose-700 shadow-sm" : "text-slate-500"
                    }`}
                  >
                    {busy === "prov" && d.voice_provider !== v ? "Casting…" : label}
                  </button>
                ))}
              </div>
              <p className="mt-1 text-[11px] leading-snug text-slate-500">
                {d.voice_provider === "elevenlabs"
                  ? "ElevenLabs performs each line with emotion tags. Voices come from your ElevenLabs account (add more under Voices there, then switch Sarvam → ElevenLabs to re-cast)."
                  : d.elevenlabs_ready
                    ? "Switch to ElevenLabs for real acting — every character gets a fitting voice from your account."
                    : "For real acting add ELEVENLABS_API_KEY to the Railway api and worker variables."}
              </p>
              {d.narrator_voice && (
                <div className="mt-2 flex flex-wrap items-center gap-1.5 text-sm">
                  <span className="font-semibold text-slate-600">Narrator:</span>
                  <select
                    value={d.narrator_voice.id}
                    onChange={(e) =>
                      act("narr", `/series/${d.id}/characters/narrator`, { voice: { id: e.target.value } }, "PATCH")
                    }
                    className="rounded-lg border border-gray-300 bg-white px-2 py-1 text-sm"
                  >
                    {!d.voices.some((v) => v.id === d.narrator_voice?.id) && (
                      <option value={d.narrator_voice.id}>{d.narrator_voice.name || d.narrator_voice.id}</option>
                    )}
                    {d.voices.map((v) => (
                      <option key={v.id} value={v.id}>
                        {voiceLabel(v)}
                      </option>
                    ))}
                  </select>
                  <button
                    onClick={() => testVoice("narrator")}
                    disabled={playing === "narrator"}
                    className="rounded-lg border border-gray-300 px-2 py-1 font-semibold hover:bg-slate-50 disabled:opacity-50"
                  >
                    {playing === "narrator" ? "🔊 …" : "🔊 Test"}
                  </button>
                </div>
              )}
            </div>
            <div className="rounded-xl border border-gray-200 p-3">
              <label className="flex items-center gap-2 text-sm font-bold text-slate-700">
                <input
                  type="checkbox"
                  checked={d.talking}
                  disabled={!!busy || (!d.talking && !d.talking_ready)}
                  onChange={(e) => act("talk", `/series/${d.id}/settings`, { talking: e.target.checked }, "PATCH")}
                />
                🗣 Real talking video
              </label>
              <p className="mt-1 text-[11px] leading-snug text-slate-500">
                Each character is drawn <b>in</b> the scene (office chair, canteen, meeting room — face kept from their
                portrait) and every line becomes a lip-synced clip: mouth, head and hands move like a real actor.
                Narrator lines stay pictures.
              </p>
              <p className="mt-1 text-[11px] font-semibold text-amber-700">
                {d.talking_ready
                  ? `Extra ≈ ₹${Math.round(d.episode_minutes * 60 * 0.025 * USD_INR + 8 * 0.04 * USD_INR)} per ${d.episode_minutes}-min episode (~₹130/min, Replicate, billed by them).`
                  : "Needs REPLICATE_API_TOKEN in the Railway api and worker variables (and R2 storage)."}
              </p>
            </div>
          </div>
        </Card>
      )}

      {/* Characters */}
      {d.characters.length > 0 && (
        <Card className="p-4">
          <div className="mb-3 flex flex-wrap items-center gap-2">
            <h2 className="text-lg font-extrabold text-slate-800">Characters</h2>
            <span className="text-xs text-slate-500">
              Each has a voice and 4 mood faces (calm / happy / angry / scared) used on the drama cards.
            </span>
          </div>
          <div className="grid gap-3 md:grid-cols-2">
            {d.characters.map((c) => (
              <div key={c.id} className="rounded-xl border border-gray-200 p-3">
                <div className="flex gap-1.5">
                  {MOODS.map((m) => (
                    <div key={m} className="relative w-1/4 overflow-hidden rounded-lg bg-slate-100" style={{ aspectRatio: "4/5" }}>
                      {c.portraits?.[m] ? (
                        // eslint-disable-next-line @next/next/no-img-element
                        <img src={fileUrl(c.portraits[m])} alt={m} className="h-full w-full object-cover" />
                      ) : (
                        <div className="flex h-full items-center justify-center text-lg opacity-40">{MOOD_ICON[m]}</div>
                      )}
                      <span className="absolute bottom-0.5 left-0.5 rounded bg-black/50 px-1 text-[10px] text-white">
                        {MOOD_ICON[m]}
                      </span>
                    </div>
                  ))}
                </div>
                <div className="mt-2 flex flex-wrap items-center gap-2">
                  <input
                    defaultValue={c.name}
                    onBlur={(e) =>
                      e.target.value.trim() &&
                      e.target.value.trim() !== c.name &&
                      act(`name-${c.id}`, `/series/${d.id}/characters/${c.id}`, { name: e.target.value }, "PATCH")
                    }
                    className="w-36 rounded-md border border-transparent px-1 text-base font-extrabold text-slate-800 hover:border-gray-300 focus:border-rose-400"
                    title="Click to rename (applies to episodes written from now on)"
                  />
                  <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold capitalize">
                    {ROLE_ICON[c.role] || "🎭"} {c.role} · {c.gender === "female" ? "F" : "M"} {c.age}
                  </span>
                </div>
                {c.personality && <p className="mt-1 text-xs text-slate-600">{c.personality}</p>}
                {c.speech_style && <p className="text-xs italic text-slate-500">🗣 {c.speech_style}</p>}
                <div className="mt-2 flex flex-wrap items-center gap-1.5">
                  <select
                    value={c.voice?.id || ""}
                    onChange={(e) =>
                      act(`voice-${c.id}`, `/series/${d.id}/characters/${c.id}`, { voice: { id: e.target.value } }, "PATCH")
                    }
                    className="rounded-lg border border-gray-300 bg-white px-2 py-1 text-sm"
                    title="Voice for this character"
                  >
                    {!d.voices.some((v) => v.id === c.voice?.id) && c.voice?.id && (
                      <option value={c.voice.id}>{c.voice.name || c.voice.id}</option>
                    )}
                    {d.voices.map((v) => (
                      <option key={v.id} value={v.id}>
                        {voiceLabel(v)}
                      </option>
                    ))}
                  </select>
                  <button
                    onClick={() => testVoice(c.id)}
                    disabled={playing === c.id}
                    className="rounded-lg border border-gray-300 px-2 py-1 text-sm font-semibold hover:bg-slate-50 disabled:opacity-50"
                  >
                    {playing === c.id ? "🔊 …" : "🔊 Test"}
                  </button>
                  <button
                    onClick={() => act(`face-${c.id}`, `/series/${d.id}/portraits`, { char: c.id, fresh: true })}
                    disabled={!!busy || !!setupRunning}
                    className="rounded-lg border border-gray-300 px-2 py-1 text-sm font-semibold hover:bg-slate-50 disabled:opacity-50"
                    title="Draw a new face for this character (4 pictures, ~3 min)"
                  >
                    🎨 New face
                  </button>
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}

      {/* Make episodes */}
      {d.characters.length > 0 && (
        <Card className="space-y-3 p-4">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-lg font-extrabold text-slate-800">Episodes</h2>
            <span className="text-xs text-slate-500">
              One click makes the whole episode (script → voices → drama cards → video). Watch it, then publish from its
              page.
            </span>
          </div>
          <div className="flex flex-wrap items-center gap-2 rounded-xl bg-rose-50 p-3">
            <button
              onClick={() => act("ep1", `/series/${d.id}/episodes`, { count: 1 })}
              disabled={!!busy || !!setupRunning || writing}
              className="rounded-xl bg-rose-600 px-4 py-2 text-sm font-bold text-white shadow-sm hover:bg-rose-700 disabled:opacity-50"
            >
              {busy === "ep1" ? "Starting…" : `▶ Make episode ${d.next_episode}`}
            </button>
            <button
              onClick={() => act("ep6", `/series/${d.id}/episodes`, { count: 6 - (d.next_episode - 1) % 6 })}
              disabled={!!busy || !!setupRunning || writing}
              className="rounded-xl border border-rose-300 bg-white px-3 py-2 text-sm font-bold text-rose-700 hover:bg-rose-100 disabled:opacity-50"
              title="Queue the rest of this week's episodes — they are made one after another"
            >
              ⏩ Make rest of week ({6 - ((d.next_episode - 1) % 6)})
            </button>
            {d.next_plan && (
              <span className="min-w-0 flex-1 text-xs text-slate-600">
                <b>Next:</b> {d.next_plan.title} — {d.next_plan.plot.slice(0, 160)}
                {d.next_plan.plot.length > 160 ? "…" : ""}
              </span>
            )}
            {setupRunning && <span className="text-xs text-amber-700">Wait for the characters to finish.</span>}
          </div>

          {d.episodes.length > 0 && (
            <div className="divide-y divide-gray-100 rounded-xl border border-gray-200">
              {d.episodes.map((e) => {
                const n = e.episode_no || 0;
                const running = e.job && (e.job.status === "queued" || e.job.status === "running");
                return (
                  <div key={e.id} className="flex flex-wrap items-center gap-3 px-3 py-2">
                    <div className="w-24 shrink-0 overflow-hidden rounded-md bg-slate-100" style={{ aspectRatio: "16/9" }}>
                      {e.thumbnail_url && (
                        // eslint-disable-next-line @next/next/no-img-element
                        <img src={fileUrl(e.thumbnail_url)} alt="" className="h-full w-full object-cover" />
                      )}
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="text-xs font-bold text-slate-400">
                        EP {n} · {DAYS[(n - 1) % 6]} · Week {Math.floor((n - 1) / 6) + 1}
                      </div>
                      <Link href={`/videos/${e.id}`} className="block truncate font-bold text-slate-800 hover:text-rose-700">
                        {e.title}
                      </Link>
                      {d.summaries[String(n)] && (
                        <div className="truncate text-xs text-slate-500">{d.summaries[String(n)]}</div>
                      )}
                      {(e.final_url || (e.visual_notes?.length ?? 0) > 0) && (
                        <div className="mt-0.5 text-[11px] font-semibold">
                          {(e.talk_clips ?? 0) > 0 ? (
                            <span className="text-emerald-700">🗣 {e.talk_clips} talking clip(s)</span>
                          ) : (
                            <span className="text-slate-500">🖼 Pictures only</span>
                          )}
                        </div>
                      )}
                      {e.job?.status === "failed" && e.job.error && (
                        <div className="mt-0.5 break-words text-[11px] font-semibold text-rose-600">⚠ {e.job.error}</div>
                      )}
                      {(e.visual_notes?.length ?? 0) > 0 && (
                        <details className="mt-0.5 text-[11px] text-slate-500">
                          <summary className="cursor-pointer">How the visuals were made</summary>
                          {e.visual_notes!.map((ln, i) => (
                            <div key={i} className="break-words">{ln}</div>
                          ))}
                        </details>
                      )}
                    </div>
                    <div className="flex items-center gap-2 text-xs">
                      {running && (
                        <span className="font-semibold text-amber-700">
                          {e.job?.type} {e.job?.progress != null ? `${Math.round(e.job.progress)}%` : "…"}
                        </span>
                      )}
                      {e.job?.status === "failed" && (
                        <span className="max-w-[16rem] truncate font-semibold text-rose-600" title={e.job.error || ""}>
                          ⚠ {e.job.type} failed
                        </span>
                      )}
                      <StatusPill status={e.status} />
                      {!running && (e.status === "rendered" || e.status === "failed" || e.job?.status === "failed") && (
                        <button
                          onClick={() =>
                            window.confirm(
                              `Remake episode ${n} with the current voices${d.talking ? " and real talking video" : ""}? ` +
                                "Same story; voices, visuals and video are made again" +
                                (d.talking ? ` (talking video ≈ ₹${Math.round(d.episode_minutes * 60 * 0.025 * USD_INR)}).` : "."),
                            ) && act(`remake-${e.id}`, `/series/${d.id}/episodes/${e.id}/remake`, {})
                          }
                          disabled={!!busy}
                          className="rounded-lg border border-rose-300 px-2 py-1 font-semibold text-rose-700 hover:bg-rose-50 disabled:opacity-50"
                          title="Same script, new performance with the current voices / talking video"
                        >
                          {busy === `remake-${e.id}` ? "…" : "♻ Remake"}
                        </button>
                      )}
                      {!running && (e.status === "rendered" || e.status === "failed" || e.job?.status === "failed") && (
                        <button
                          onClick={() =>
                            window.confirm(
                              `Redo only the video of episode ${n}${d.talking ? " with real talking video" : ""}? ` +
                                "The voices stay exactly as they are; visuals and the final video are made again" +
                                (d.talking ? ` (talking video ≈ ₹${Math.round(d.episode_minutes * 60 * 0.025 * USD_INR)}).` : "."),
                            ) && act(`redo-${e.id}`, `/series/${d.id}/episodes/${e.id}/redo-video`, {})
                          }
                          disabled={!!busy}
                          className="rounded-lg border border-indigo-300 px-2 py-1 font-semibold text-indigo-700 hover:bg-indigo-50 disabled:opacity-50"
                          title="Keep the current voice takes; redo visuals (talking video if on) and render"
                        >
                          {busy === `redo-${e.id}` ? "…" : "🎬 Redo video only"}
                        </button>
                      )}
                      <Link
                        href={`/videos/${e.id}`}
                        className="rounded-lg border border-gray-300 px-2 py-1 font-semibold hover:bg-slate-50"
                      >
                        {e.final_url ? "▶ Review" : "Open"}
                      </Link>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </Card>
      )}

      {/* Sunday movie */}
      {d.episodes.length > 0 && (
        <Card className="space-y-3 p-4">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-lg font-extrabold text-slate-800">🎬 Sunday movie</h2>
            <span className="text-xs text-slate-500">
              Joins this week&apos;s episodes into one long video with chapters — fresh views from people who missed the week.
            </span>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              onClick={() => act("movie", `/series/${d.id}/movie`, {})}
              disabled={!!busy || weekRendered < 2}
              className="rounded-xl bg-slate-900 px-4 py-2 text-sm font-bold text-white hover:bg-slate-700 disabled:opacity-50"
            >
              {busy === "movie" ? "Starting…" : `🎬 Make Week ${week} movie`}
            </button>
            <span className="text-xs text-slate-500">
              {weekRendered}/6 episodes of week {week} ready{weekRendered < 6 ? " (best with all 6)" : ""}
            </span>
          </div>
          {d.movies.map((m) => (
            <div key={m.id} className="flex flex-wrap items-center gap-2 rounded-lg border border-gray-200 px-3 py-2 text-sm">
              <Link href={`/videos/${m.id}`} className="min-w-0 flex-1 truncate font-bold hover:text-rose-700">
                {m.title}
              </Link>
              {m.job && (m.job.status === "queued" || m.job.status === "running") && (
                <span className="text-xs text-amber-700">joining {m.job.progress != null ? `${Math.round(m.job.progress)}%` : "…"}</span>
              )}
              {m.job?.status === "failed" && <span className="text-xs text-rose-600">⚠ {m.job.error?.slice(0, 80)}</span>}
              <StatusPill status={m.status} />
            </div>
          ))}
        </Card>
      )}

      {/* Week plans */}
      {d.weeks.length > 0 && (
        <Card className="p-4">
          <h2 className="mb-2 text-lg font-extrabold text-slate-800">Story plan</h2>
          {d.weeks.map((w, wi) => (
            <details key={wi} open={wi === d.weeks.length - 1} className="mb-2">
              <summary className="cursor-pointer text-sm font-bold text-slate-700">Week {wi + 1}</summary>
              <ol className="mt-2 space-y-1.5">
                {w.map((p) => (
                  <li key={p.episode} className="text-sm">
                    <b>
                      EP {p.episode} ({DAYS[(p.episode - 1) % 6]}): {p.title}
                    </b>{" "}
                    <span className="text-slate-600">{p.plot}</span>
                    {p.cliffhanger && <span className="text-rose-600"> ⚡ {p.cliffhanger}</span>}
                  </li>
                ))}
              </ol>
            </details>
          ))}
          <p className="text-xs text-slate-400">The next week is planned automatically when episode 7, 13, … is made.</p>
        </Card>
      )}
    </div>
  );
}
