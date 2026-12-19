"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Card, EmptyState, PageHeader } from "../../components/ui";

const API = "/backend";
const fileUrl = (u?: string | null) => (!u ? "" : u.startsWith("http") ? u : `${API}${u}`);

type SeriesRow = {
  id: number;
  title: string;
  language: string;
  genres: string[];
  status: string;
  tagline: string;
  poster_url: string | null;
  episodes: number;
  rendered: number;
  characters: number;
  error: string | null;
};
type ChannelLite = { id: number; name: string };

const chip = (on: boolean) =>
  `rounded-full border px-3 py-1 text-sm font-semibold transition ${
    on ? "border-rose-500 bg-rose-50 text-rose-700" : "border-gray-300 bg-white text-slate-600 hover:border-rose-300"
  }`;

const GENRE_IDEAS: Record<string, string[]> = {
  te: [
    "Hyderabad IT office lo boss tho comedy, love track",
    "Godavari village lo paata bungalow — horror comedy",
    "College lo mystery: library lo maayamaina student",
    "Bava-maradalu love story with family drama",
  ],
  en: [
    "A small-town US diner where every customer hides a secret",
    "London flatmates who accidentally rent a haunted flat",
    "A rookie detective in Chicago chasing a silent thief",
    "Two rival wedding planners in New York fall in love",
  ],
};

export default function SeriesPage() {
  const router = useRouter();
  const [rows, setRows] = useState<SeriesRow[] | null>(null);
  const [channels, setChannels] = useState<ChannelLite[]>([]);
  const [genres, setGenres] = useState<string[]>([]);
  const [open, setOpen] = useState(false);
  const [channelId, setChannelId] = useState("");
  const [lang, setLang] = useState<"te-IN" | "en-IN">("te-IN");
  const [picked, setPicked] = useState<string[]>([]);
  const [idea, setIdea] = useState("");
  const [minutes, setMinutes] = useState(18);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const load = () =>
    fetch(`${API}/series`, { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : []))
      .then(setRows)
      .catch(() => setRows([]));

  useEffect(() => {
    load();
    fetch(`${API}/channels`)
      .then((r) => (r.ok ? r.json() : []))
      .then((c: ChannelLite[]) => {
        setChannels(c);
        if (c[0]) setChannelId(String(c[0].id));
      })
      .catch(() => {});
    fetch(`${API}/series/genres`)
      .then((r) => (r.ok ? r.json() : { genres: [] }))
      .then((g) => setGenres(g.genres || []))
      .catch(() => {});
  }, []);

  const create = async () => {
    setBusy(true);
    setErr(null);
    try {
      const res = await fetch(`${API}/series`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ channel_id: Number(channelId), language: lang, genres: picked, idea, episode_minutes: minutes }),
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(body.detail || `Failed (${res.status})`);
      router.push(`/series/${body.id}`);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
      setBusy(false);
    }
  };

  const lk = lang === "en-IN" ? "en" : "te";

  return (
    <div className="mx-auto max-w-6xl">
      <PageHeader
        icon="🎭"
        title="Web Series"
        subtitle="AI stories with voiced characters · an episode a day (Mon–Sat) · Sunday = the week as one movie"
        actions={
          <button
            onClick={() => setOpen((o) => !o)}
            className="rounded-xl bg-rose-600 px-4 py-2 text-sm font-bold text-white shadow-sm hover:bg-rose-700"
          >
            {open ? "Close" : "+ New series"}
          </button>
        }
      />

      {open && (
        <Card className="mb-4 space-y-4 p-4">
          <div className="grid gap-3 sm:grid-cols-3">
            <div>
              <label className="mb-1 block text-[11px] font-bold uppercase tracking-wide text-slate-500">Channel</label>
              <select
                value={channelId}
                onChange={(e) => setChannelId(e.target.value)}
                className="w-full rounded-lg border border-gray-300 bg-white px-2.5 py-1.5 text-sm"
              >
                {channels.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-[11px] font-bold uppercase tracking-wide text-slate-500">Language</label>
              <div className="flex gap-1 rounded-xl bg-slate-100 p-1">
                {(
                  [
                    ["te-IN", "తెలుగు Telugu", "Telugu nativity: Telugu names, places, family drama, punch dialogues"],
                    ["en-IN", "English · US/UK", "US/UK nativity: American and British characters, cities and culture"],
                  ] as const
                ).map(([v, label, title]) => (
                  <button
                    key={v}
                    type="button"
                    title={title}
                    onClick={() => setLang(v)}
                    className={`flex-1 rounded-lg px-3 py-1.5 text-sm font-bold ${
                      lang === v ? "bg-white text-rose-700 shadow-sm" : "text-slate-500"
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>
            <div>
              <label className="mb-1 block text-[11px] font-bold uppercase tracking-wide text-slate-500">
                Episode length
              </label>
              <div className="flex flex-wrap items-center gap-1.5">
                {[2, 5, 15, 18, 20].map((m) => (
                  <button key={m} type="button" onClick={() => setMinutes(m)} className={chip(minutes === m)}>
                    {m} min{m === 18 ? " ★" : ""}
                  </button>
                ))}
                <label className="flex items-center gap-1 text-sm text-slate-600" title="Any length from 2 to 30 minutes">
                  <input
                    type="number"
                    min={2}
                    max={30}
                    value={minutes}
                    onChange={(e) => setMinutes(Math.round(Number(e.target.value) || 0))}
                    className="w-16 rounded-lg border border-gray-300 px-2 py-1 text-[16px]"
                  />
                  min
                </label>
              </div>
              <p className="mt-1 text-[11px] leading-snug text-slate-500">
                {minutes < 2 || minutes > 30
                  ? "Pick 2–30 minutes."
                  : minutes <= 5
                    ? "Short drama: fewer scenes, pictures and voice — roughly a quarter of the cost of a 15-min episode. Great for testing."
                    : "Longer episodes = more watch time per view; cost grows with length (~₹60–70 for 18 min)."}
              </p>
            </div>
          </div>
          <div>
            <label className="mb-1 block text-[11px] font-bold uppercase tracking-wide text-slate-500">
              Genres (pick 1–3)
            </label>
            <div className="flex flex-wrap gap-1.5">
              {genres.map((g) => (
                <button
                  key={g}
                  type="button"
                  onClick={() =>
                    setPicked((p) => (p.includes(g) ? p.filter((x) => x !== g) : p.length >= 3 ? p : [...p, g]))
                  }
                  className={chip(picked.includes(g))}
                >
                  {g}
                </button>
              ))}
            </div>
          </div>
          <div>
            <label className="mb-1 block text-[11px] font-bold uppercase tracking-wide text-slate-500">
              Story idea (optional — leave empty and Claude invents one)
            </label>
            <textarea
              rows={2}
              value={idea}
              onChange={(e) => setIdea(e.target.value)}
              placeholder={GENRE_IDEAS[lk][0]}
              className="w-full rounded-lg border border-gray-300 px-2.5 py-1.5 text-[16px]"
            />
            <div className="mt-1 flex flex-wrap gap-1.5">
              {GENRE_IDEAS[lk].map((t) => (
                <button key={t} type="button" onClick={() => setIdea(t)} className={chip(idea === t)}>
                  {t}
                </button>
              ))}
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <button
              onClick={create}
              disabled={busy || !channelId || !picked.length || minutes < 2 || minutes > 30}
              className="rounded-xl bg-rose-600 px-5 py-2 text-sm font-bold text-white shadow-sm hover:bg-rose-700 disabled:opacity-50"
            >
              {busy ? "Creating…" : "🎬 Create series"}
            </button>
            <span className="text-xs text-slate-500">
              Claude writes the story bible (characters, week-1 plan), each character gets a voice and 4 mood portraits.
              Setting up takes ~15–25 min (free pictures come one every ~45 s). A few rupees of Claude.
            </span>
            {err && <span className="text-sm font-semibold text-rose-600">{err}</span>}
          </div>
        </Card>
      )}

      {rows === null ? (
        <p className="text-sm text-slate-500">Loading…</p>
      ) : rows.length === 0 ? (
        <EmptyState icon="🎭" title="No series yet" desc="Create your first web series — Telugu or English." />
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {rows.map((s) => (
            <Link key={s.id} href={`/series/${s.id}`}>
              <Card className="overflow-hidden transition hover:shadow-md">
                <div className="relative aspect-video bg-slate-800">
                  {s.poster_url && (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img src={fileUrl(s.poster_url)} alt="" className="h-full w-full object-cover opacity-90" />
                  )}
                  <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/80 p-3">
                    <div className="text-lg font-extrabold text-white">{s.title}</div>
                    <div className="text-xs text-white/80">{s.tagline}</div>
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2 p-3 text-xs">
                  <span className="rounded-full bg-slate-100 px-2 py-0.5 font-bold">
                    {s.language === "en-IN" ? "English" : "తెలుగు"}
                  </span>
                  {s.genres.map((g) => (
                    <span key={g} className="rounded-full bg-rose-50 px-2 py-0.5 font-semibold text-rose-700">
                      {g}
                    </span>
                  ))}
                  <span className="ml-auto font-semibold text-slate-600">
                    {s.status === "planning" ? "Setting up…" : s.status === "failed" ? "⚠ Setup failed" : `${s.rendered}/${s.episodes} episodes ready`}
                  </span>
                </div>
              </Card>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
