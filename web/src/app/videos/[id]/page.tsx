"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { Button, Input, SaveButton, StatusPill } from "../../../components/ui";
import { MathCheckPanel, type LessonCheck } from "./MathCheck";
import { QuestionBankRow, type LessonQBank } from "./QuestionBank";
import { FactShortsCard } from "./FactShorts";
import MusicPicker from "../../../components/MusicPicker";
import { usePolling } from "../../../lib/usePolling";
import OverlayPlaylistEditor, {
  legacyToItems,
  type OverlayItem,
} from "../../../components/OverlayPlaylistEditor";
import {
  DEFAULT_TEACHER_VOICE,
  LESSON_PACES,
  PACE_PRESETS,
  paceLabel,
  parseVoiceKey,
  teacherVoiceGroups,
  voiceFitsTeacher,
  voiceKey,
  voicesForModel,
  type LessonVoice,
  type TeacherKind,
} from "../../../lib/voices";

const API = "/backend"; // same-origin proxy: checks login, adds the API key

const absUrl = (u?: string | null) =>
  !u ? undefined : u.startsWith("http") ? u : `${API}${u}`;

type Video = {
  id: number;
  channel_id: number;
  topic: string;
  status: string;
  script?: string | null;
  title?: string | null;
  description?: string | null;
  tags?: string[] | null;
  final_url?: string | null;
  short_url?: string | null;
  subtitles_url?: string | null;
  social_shots?: string | null;
  kind?: string | null;
  youtube_url?: string | null;
  music_url?: string | null;
  music_volume?: number | null;
  music_enabled?: boolean | null;
  thumbnail_url?: string | null;
  overlay_type?: string | null;
  overlay_text?: string | null;
  overlay_image_url?: string | null;
  overlay_position?: string | null;
  overlay_playlist?: string | null;
};

type SeoMeta = { titles: string[]; description: string; tags: string[] };

type Scene = {
  id: number;
  order: number;
  narration: string;
  visual_prompt?: string | null;
  motion?: string | null;
  audio_url?: string | null;
  audio_duration?: number | null;
  image_keywords?: string | null;
  visual_url?: string | null;
  visual_type?: string | null;
  visual_kind?: string | null;
  sub_visuals?: string | null;
  visual_beats?: string | null;
  slide?: string | null;
  voice_id?: string | null;
  tts_model?: string | null;
  tts_pace?: number | null;
};

type Job = {
  id: number;
  type: string;
  status: string;
  attempts: number;
  progress?: number | null;
  error?: string | null;
  created_at?: string | null;
  finished_at?: string | null;
};

type Detail = { video: Video; scenes: Scene[]; jobs: Job[]; lesson_theme?: string | null;
  lesson_teacher?: string | null;
  lesson_check?: LessonCheck | null;
  lesson_language?: string | null;
  lesson_notes?: { public_ready: boolean; url: string | null } | null;
  lesson_qbank?: LessonQBank | null;
  lesson_voice?: LessonVoice | null;
  lesson_syllabus?: string | null;
  lesson_thumb?: { title: string; tag: string } | null;
  lesson_format?: "chapter" | "facts" | "story" | null;
  lesson_pause?: string | null;
  lesson_visuals?: Record<string, { kind: "anim" | "picture"; label: string; ready: boolean; url?: string | null }> | null;
  lesson_chapters?: { t: string; title: string }[] | null;
  // Series episode voiced by ElevenLabs: the model string + the series' cast.
  el_voices?: { model: string; voices: { id: string; name: string; gender: string }[] } | null;
};

type VoiceChoice = { id: string; label: string; gender: string; recommended?: boolean };

type ConnLite = {
  id: number;
  channel_id: number;
  platform: string;
  external_id?: string | null;
  display_name?: string | null;
  can_upload_captions?: boolean;
};

type PubLite = {
  id: number;
  status: string;
  url?: string | null;
  external_id?: string | null;
  privacy?: string | null;
  publish_at?: string | null;
  error?: string | null;
  created_at?: string | null;
};

// <input type="datetime-local"> value (local time, minute precision)
const toLocalInput = (d: Date) => {
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
};
// Default slot: tomorrow 18:00 local (prime time)
const defaultScheduleSlot = () => {
  const d = new Date();
  d.setDate(d.getDate() + 1);
  d.setHours(18, 0, 0, 0);
  return toLocalInput(d);
};

type SceneDraft = {
  narration: string;
  visual_prompt: string;
  motion: string;
  visual_kind: string;
};

{/* Status pill styles/labels now come from the shared UI kit (StatusPill) */}

const JOB_TYPE_LABELS: Record<string, string> = {
  render: "Generate Video",
  publish: "Publish to YouTube",
};

const BUSY_STATUSES = ["scripting", "voicing", "rendering"];
const MOTION_OPTIONS = ["", "zoom_in", "zoom_out", "pan_left", "pan_right"];

export default function VideoEditorPage() {
  const params = useParams();
  const videoId = String(params.id);

  const [data, setData] = useState<Detail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<"script" | "scenes" | "output" | "publish">("script");

  // Deep-link support (?tab=scenes from Manual create) — script is already
  // ready there, so land on Scenes to generate voice + visuals next.
  useEffect(() => {
    const t = new URLSearchParams(window.location.search).get("tab");
    if (t === "scenes" || t === "output" || t === "script" || t === "publish") setTab(t);
  }, []);

  // Script-tab drafts
  const [dTitle, setDTitle] = useState("");
  const [dDescription, setDDescription] = useState("");
  const [dTags, setDTags] = useState("");
  const [dScript, setDScript] = useState("");
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  // Scene drafts keyed by scene id
  const [sceneDrafts, setSceneDrafts] = useState<Record<number, SceneDraft>>({});
  const [copiedId, setCopiedId] = useState<number | null>(null);

  // Script drafts sync from server until the user edits (dirty flag), so a
  // job completing via polling populates the form without clobbering typing.
  const scriptDirtyRef = useRef(false);
  const chFetchedAtRef = useRef(0);

  const load = useCallback(async () => {
    try {
      const res = await fetch(`${API}/videos/${videoId}`, { cache: "no-store" });
      // Railway's edge rate-limits busy polling (429) — the job is fine; keep
      // showing the last data and try again on the next tick.
      if (res.status === 429) return;
      if (!res.ok) throw new Error(`API error ${res.status}`);
      const detail: Detail = await res.json();
      setData(detail);
      setError(null);
      setMusicVolPct((prev) =>
        prev ?? Math.round((detail.video.music_volume ?? 0.22) * 100)
      );
      // Best-effort: channel defaults (music, voice, overlay) — once a minute is plenty.
      if (Date.now() - chFetchedAtRef.current < 60_000) return;
      chFetchedAtRef.current = Date.now();
      fetch(`${API}/channels`)
        .then((r) => (r.ok ? r.json() : []))
        .then((chs) => {
          const ch = (
            chs as Array<{
              id: number; name?: string | null; music_url?: string | null;
              language?: string | null; voice_id?: string | null;
              tts_model?: string | null; tts_pace?: number | null;
              visual_segment_seconds?: number | null;
              overlay_type?: string | null; overlay_text?: string | null;
              overlay_image_url?: string | null; overlay_position?: string | null;
              overlay_playlist?: string | null;
            }>
          ).find((x) => x.id === detail.video.channel_id);
          setChannelMusicUrl(ch?.music_url ?? null);
          setChannelName(ch?.name || "");
          setChannelDefaults({
            language: ch?.language, voice_id: ch?.voice_id,
            tts_model: ch?.tts_model, tts_pace: ch?.tts_pace,
            visual_segment_seconds: ch?.visual_segment_seconds,
          });
          setChannelOverlay({
            type: ch?.overlay_type, text: ch?.overlay_text,
            image_url: ch?.overlay_image_url, position: ch?.overlay_position,
            playlist: ch?.overlay_playlist,
          });
          if (ovInitForRef.current !== detail.video.id) {
            ovInitForRef.current = detail.video.id;
            const fromVideo = legacyToItems(detail.video);
            setOvItems(
              fromVideo.length
                ? fromVideo
                : legacyToItems({
                    overlay_type: ch?.overlay_type,
                    overlay_text: ch?.overlay_text,
                    overlay_image_url: ch?.overlay_image_url,
                    overlay_position: ch?.overlay_position,
                    overlay_playlist: ch?.overlay_playlist,
                  })
            );
          }
        })
        .catch(() => {});
      if (!scriptDirtyRef.current) {
        setDTitle(detail.video.title || "");
        setDDescription(detail.video.description || "");
        setDTags((detail.video.tags || []).join(", "));
        setDScript(detail.video.script || "");
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load video");
    } finally {
      setLoading(false);
    }
  }, [videoId]);

  useEffect(() => {
    load();
  }, [load]);

  const busy =
    !!data &&
    (BUSY_STATUSES.includes(data.video.status) ||
      data.jobs.some((j) => j.status === "queued" || j.status === "running"));

  const renderProgress =
    data?.jobs.find(
      (j) => j.type === "render" && (j.status === "running" || j.status === "queued")
    )?.progress ?? null;

  const estTotalDuration = data
    ? data.scenes.reduce(
        (acc, s) =>
          acc +
          (s.audio_duration ||
            (s.narration ? s.narration.trim().split(/\s+/).length / 2.17 : 0)),
        0
      )
    : 0;
  const recShots = Math.min(4, Math.max(1, Math.round(estTotalDuration / 150) || 1));
  const possibleShots = data?.scenes.length || 0;
  const minShots60 = Math.max(1, Math.ceil(estTotalDuration / 60) || 1);

  // Refresh while a job runs — every 5 s, and only while this tab is visible.
  usePolling(load, 5000, !!busy);

  const [seoMeta, setSeoMeta] = useState<SeoMeta | null>(null);
  const [seoBusy, setSeoBusy] = useState(false);
  const [thumbPrompt, setThumbPrompt] = useState("");
  const [thumbTitle, setThumbTitle] = useState("");
  const [thumbTag, setThumbTag] = useState("");
  const [thumbBusy, setThumbBusy] = useState(false);

  const generateSeo = async () => {
    setError(null);
    setSeoBusy(true);
    try {
      const res = await fetch(`${API}/videos/${videoId}/generate-metadata`, {
        method: "POST",
      });
      if (!res.ok) {
        const b = await res.json().catch(() => ({}));
        throw new Error(b?.detail || `SEO generation failed (${res.status})`);
      }
      setSeoMeta(await res.json());
    } catch (e) {
      setError(e instanceof Error ? e.message : "SEO generation failed");
    } finally {
      setSeoBusy(false);
    }
  };

  const applyTitle = (t: string) => {
    scriptDirtyRef.current = true;
    setDTitle(t);
  };

  const applyDescription = () => {
    if (!seoMeta) return;
    scriptDirtyRef.current = true;
    setDDescription(seoMeta.description);
    setDTags(seoMeta.tags.join(", "));
  };

  useEffect(() => {
    if (data?.lesson_thumb) {
      setThumbTitle(data.lesson_thumb.title || "");
      setThumbTag(data.lesson_thumb.tag || "");
    }
  }, [data?.lesson_thumb?.title, data?.lesson_thumb?.tag]);

  const generateThumbnail = async () => {
    setError(null);
    setThumbBusy(true);
    try {
      const res = await fetch(`${API}/videos/${videoId}/generate-thumbnail`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(
          data?.video?.kind === "lesson" && (data?.lesson_language === "en-IN" || data?.lesson_format === "facts")
            ? {
                thumb_title: thumbTitle,
                thumb_tag: thumbTag,
                // Facts: a new seed picks another of the creator's photos on regenerate.
                ...(data?.lesson_format === "facts" && data?.video?.thumbnail_url
                  ? { seed: Math.floor(Math.random() * 1e6) }
                  : {}),
              }
            : { prompt: thumbPrompt || undefined }
        ),
      });
      if (!res.ok) {
        const b = await res.json().catch(() => ({}));
        throw new Error(b?.detail || `Thumbnail failed (${res.status})`);
      }
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Thumbnail generation failed");
    } finally {
      setThumbBusy(false);
    }
  };

  const saveScript = async (): Promise<boolean> => {
    setSavedMsg(null);
    try {
      const res = await fetch(`${API}/videos/${videoId}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title: dTitle,
          description: dDescription,
          script: dScript,
          tags: dTags
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean),
        }),
      });
      if (!res.ok) throw new Error(await res.text());
      scriptDirtyRef.current = false;
      await load();
      return true;
    } catch (e) {
      setSavedMsg(e instanceof Error ? e.message : "Save failed");
      return false;
    }
  };

  const draftOf = (scene: Scene): SceneDraft =>
    sceneDrafts[scene.id] ?? {
      narration: scene.narration,
      visual_prompt: scene.visual_prompt || "",
      motion: scene.motion || "",
      visual_kind: scene.visual_kind || "image",
    };

  const setDraft = (scene: Scene, patch: Partial<SceneDraft>) =>
    setSceneDrafts((prev) => ({
      ...prev,
      // Seed from the scene's saved values (NOT empty strings) so switching
      // kind dropdowns never blanks the prompt/narration boxes.
      [scene.id]: { ...draftOf(scene), ...patch },
    }));

  const saveScene = async (scene: Scene): Promise<boolean> => {
    const d = draftOf(scene);
    try {
      const res = await fetch(`${API}/scenes/${scene.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          narration: d.narration,
          visual_prompt: d.visual_prompt,
          motion: d.motion || null,
          visual_kind: d.visual_kind || null,
        }),
      });
      if (!res.ok) throw new Error(await res.text());
      await load();
      return true;
    } catch (e) {
      setError(e instanceof Error ? e.message : "Scene save failed");
      return false;
    }
  };

  const generateVoice = async () => {
    const res = await fetch(`${API}/videos/${videoId}/voice`, {
      method: "POST",
    });
    if (res.ok) {
      await load();
    } else {
      setError(`Voice request failed (${res.status})`);
    }
  };

  const revoiceScene = async (sceneId: number) => {
    const res = await fetch(`${API}/scenes/${sceneId}/voice`, {
      method: "POST",
    });
    if (res.ok) {
      await load();
    } else {
      setError(`Re-voice failed (${res.status})`);
    }
  };

  const [uploadingId, setUploadingId] = useState<number | null>(null);
  const [bulkKind, setBulkKind] = useState("image");

  // Speakers for a model: Sarvam's fixed lists, or the series' ElevenLabs cast.
  const voiceList = (model: string): VoiceChoice[] => {
    const el = data?.el_voices;
    if (el && model === el.model) {
      return el.voices.map((v) => ({
        id: v.id,
        label: v.name,
        gender: v.gender.toLowerCase() === "female" ? "Female" : "Male",
      }));
    }
    return voicesForModel(model);
  };

  const [bulkVoiceModel, setBulkVoiceModel] = useState("");
  const [bulkVoice, setBulkVoice] = useState("");
  const [bulkPace, setBulkPace] = useState("");

  const [bulkPreviewing, setBulkPreviewing] = useState(false);
  const [bulkPreviewPlaying, setBulkPreviewPlaying] = useState(false);
  const bulkPreviewCacheRef = useRef<Map<string, string>>(new Map());
  const bulkPreviewAudioRef = useRef<HTMLAudioElement | null>(null);

  const applyVoicesToAll = async () => {
    setError(null);
    const res = await fetch(`${API}/videos/${videoId}/scenes-voice`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        voice_id: bulkVoice || null,
        tts_model: bulkVoiceModel || null,
        tts_pace: bulkPace === "" ? null : Number(bulkPace),
      }),
    });
    if (res.ok) await load();
    else setError(`Apply voices failed (${res.status})`);
  };

  // Which preview button owns the current sample ("bulk" or "scene-<id>"),
  // and whether that sample is still being synthesized.
  const [previewOwner, setPreviewOwner] = useState<string | null>(null);

  const stopSample = () => {
    if (bulkPreviewAudioRef.current) {
      bulkPreviewAudioRef.current.pause();
      bulkPreviewAudioRef.current.currentTime = 0;
      bulkPreviewAudioRef.current = null;
    }
    setBulkPreviewPlaying(false);
    setPreviewOwner(null);
  };

  // Play a short voice sample. Clicking the same button again stops it.
  const playVoiceSample = async (
    owner: string,
    opts: { tts_model: string; voice_id: string; tts_pace: number; text?: string; language?: string }
  ) => {
    const wasOwner = previewOwner;
    if (bulkPreviewAudioRef.current || wasOwner) {
      stopSample();
      if (wasOwner === owner) return;
    }
    const language = opts.language || channelDefaults.language || "en-IN";
    const text = (opts.text || "").trim().slice(0, 300);
    const key = `${opts.tts_model}|${opts.voice_id}|${opts.tts_pace}|${language}|${text}`;
    setError(null);
    setPreviewOwner(owner);
    let src = bulkPreviewCacheRef.current.get(key);
    if (!src) {
      setBulkPreviewing(true);
      try {
        const res = await fetch(`${API}/channels/voice-preview`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            voice_id: opts.voice_id || null,
            tts_model: opts.tts_model,
            tts_pace: opts.tts_pace,
            language,
            text: text || null,
          }),
        });
        if (!res.ok) {
          const b = await res.json().catch(() => ({}));
          throw new Error(b?.detail || `Voice test failed (${res.status})`);
        }
        const data = await res.json();
        src = `data:${data.content_type || "audio/wav"};base64,${data.audio_base64}`;
        bulkPreviewCacheRef.current.set(key, src);
      } catch (e) {
        setError(e instanceof Error ? e.message : "Voice test failed");
        setPreviewOwner(null);
        return;
      } finally {
        setBulkPreviewing(false);
      }
    }
    const audio = new Audio(src);
    bulkPreviewAudioRef.current = audio;
    audio.onended = () => {
      bulkPreviewAudioRef.current = null;
      setBulkPreviewPlaying(false);
      setPreviewOwner(null);
    };
    setBulkPreviewPlaying(true);
    audio.play().catch(() => {
      bulkPreviewAudioRef.current = null;
      setBulkPreviewPlaying(false);
      setPreviewOwner(null);
    });
  };

  // Hear a short sample of the bulk selection. Fields left as "channel
  // default" use the channel's defaults — exactly what Apply would use.
  const testBulkVoice = () =>
    playVoiceSample("bulk", {
      tts_model: bulkVoiceModel || channelDefaults.tts_model || "bulbul:v3",
      voice_id: bulkVoice || channelDefaults.voice_id || "",
      tts_pace: bulkPace === "" ? channelDefaults.tts_pace ?? 1.0 : Number(bulkPace),
    });

  // Per-scene voice picked in the dropdown but not saved yet — lets the user
  // preview it on the scene's own narration before committing.
  const [sceneVoicePick, setSceneVoicePick] = useState<Record<number, string>>({});
  const savedSceneVoice = (s: Scene) =>
    s.tts_model && s.voice_id ? `${s.tts_model}|${s.voice_id}` : "";
  const previewSceneVoice = (s: Scene, encoded: string, narration: string) => {
    const [model, voice] = encoded ? encoded.split("|") : ["", ""];
    return playVoiceSample(`scene-${s.id}`, {
      tts_model: model || channelDefaults.tts_model || "bulbul:v3",
      voice_id: voice || channelDefaults.voice_id || "",
      tts_pace: s.tts_pace ?? channelDefaults.tts_pace ?? 1.0,
      text: narration,
    });
  };

  const setSceneVoice = async (scene: Scene, encoded: string) => {
    const [model, voice] = encoded ? encoded.split("|") : [null, null];
    const res = await fetch(`${API}/scenes/${scene.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ voice_id: voice || null, tts_model: model || null }),
    });
    if (res.ok) await load();
    else setError(`Voice save failed (${res.status})`);
  };

  const applyKindToAll = async () => {
    setError(null);
    const res = await fetch(`${API}/videos/${videoId}/scenes-kind`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ visual_kind: bulkKind }),
    });
    if (res.ok) {
      setSceneDrafts({});
      await load();
    } else {
      setError(`Apply failed (${res.status})`);
    }
  };
  const [channelMusicUrl, setChannelMusicUrl] = useState<string | null>(null);
  const [channelName, setChannelName] = useState("");
  const [channelDefaults, setChannelDefaults] = useState<{
    language?: string | null;
    voice_id?: string | null;
    tts_model?: string | null;
    tts_pace?: number | null;
    visual_segment_seconds?: number | null;
  }>({});
  const [channelOverlay, setChannelOverlay] = useState<{
    type?: string | null; text?: string | null; image_url?: string | null; position?: string | null; playlist?: string | null;
  }>({});
  const [musicVolPct, setMusicVolPct] = useState<number | null>(null);
  const [lightbox, setLightbox] = useState<{ src: string; kind: string; caption?: string } | null>(null);

  useEffect(() => {
    if (!lightbox) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setLightbox(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [lightbox]);

  const uploadVideoMusic = async (file: File) => {
    setError(null);
    const fd = new FormData();
    fd.append("file", file);
    const res = await fetch(`${API}/videos/${videoId}/music`, {
      method: "POST",
      body: fd,
    });
    if (res.ok) await load();
    else setError(`Music upload failed (${res.status})`);
  };

  const removeVideoMusic = async () => {
    const res = await fetch(`${API}/videos/${videoId}/music`, {
      method: "DELETE",
    });
    if (res.ok) await load();
    else setError(`Remove failed (${res.status})`);
  };

  const [musicQuery, setMusicQuery] = useState("");
  const [fetchingMusic, setFetchingMusic] = useState(false);
  const [musicPickerOpen, setMusicPickerOpen] = useState(false);

  const useMusicUrlForVideo = async (url: string) => {
    const res = await fetch(`${API}/videos/${videoId}/fetch-music`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url }),
    });
    if (!res.ok) {
      const b = await res.json().catch(() => ({}));
      throw new Error(b?.detail || `Use track failed (${res.status})`);
    }
    await load();
  };

  const generateMusicForVideo = async (mood: string, secs: number) => {
    const res = await fetch(`${API}/videos/${videoId}/generate-music`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query: mood, seconds: secs }),
    });
    if (!res.ok) {
      const b = await res.json().catch(() => ({}));
      throw new Error(b?.detail || `Generation failed (${res.status})`);
    }
    await load();
  };

  const fetchVideoMusic = async () => {
    setError(null);
    setFetchingMusic(true);
    try {
      const res = await fetch(`${API}/videos/${videoId}/fetch-music`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query: musicQuery || undefined }),
      });
      if (!res.ok) {
        const b = await res.json().catch(() => ({}));
        throw new Error(b?.detail || `Fetch failed (${res.status})`);
      }
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Music fetch failed");
    } finally {
      setFetchingMusic(false);
    }
  };

  const [remixing, setRemixing] = useState(false);

  const [overlayBusy, setOverlayBusy] = useState(false);

  const saveAdPlaylist = async (): Promise<boolean> => {
    const res = await fetch(`${API}/videos/${videoId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        overlay_playlist: ovItems.length ? JSON.stringify(ovItems) : null,
      }),
    });
    if (!res.ok) {
      setError(`Save playlist failed (${res.status})`);
      return false;
    }
    return true;
  };

  const quickOverlay = async (action: "apply" | "remove") => {
    setError(null);
    setOverlayBusy(true);
    try {
      if (action === "apply" && !(await saveAdPlaylist())) return;
      const res = await fetch(`${API}/videos/${videoId}/overlay-quick`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action }),
      });
      if (!res.ok) {
        const b = await res.json().catch(() => ({}));
        throw new Error(b?.detail || `Overlay ${action} failed (${res.status})`);
      }
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Overlay action failed");
    } finally {
      setOverlayBusy(false);
    }
  };

  const quickRemix = async (action: "add" | "remove") => {
    setError(null);
    setRemixing(true);
    try {
      // Auto-save the current slider value first so Add uses what you see.
      if (action === "add" && musicVolPct !== null) {
        const vRes = await fetch(`${API}/videos/${videoId}`, {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ music_volume: musicVolPct / 100 }),
        });
        if (!vRes.ok) throw new Error(`Volume save failed (${vRes.status})`);
      }
      const res = await fetch(`${API}/videos/${videoId}/remix-music`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action }),
      });
      if (!res.ok) {
        const b = await res.json().catch(() => ({}));
        throw new Error(b?.detail || `Remix failed (${res.status})`);
      }
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Remix failed");
    } finally {
      setRemixing(false);
    }
  };

  const saveMusicVolume = async (): Promise<boolean> => {
    if (musicVolPct === null) return false;
    const res = await fetch(`${API}/videos/${videoId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ music_volume: musicVolPct / 100 }),
    });
    if (!res.ok) {
      setError(`Volume save failed (${res.status})`);
      return false;
    }
    await load();
    return true;
  };

  const stopJob = async (jobId: number) => {
    const res = await fetch(`${API}/jobs/${jobId}/stop`, { method: "POST" });
    if (res.ok) await load();
    else setError(`Stop failed (${res.status})`);
  };

  const [ytConn, setYtConn] = useState<ConnLite | null>(null);
  const [pubs, setPubs] = useState<PubLite[]>([]);
  const [privacySel, setPrivacySel] = useState("private");
  const [pSchedule, setPSchedule] = useState("");
  const [publishing, setPublishing] = useState(false);
  // Studio-style publish editor (drafts init once from the video's metadata)
  const [pTitle, setPTitle] = useState("");
  const [pDesc, setPDesc] = useState("");
  const [pTags, setPTags] = useState("");
  const [pKids, setPKids] = useState(false);
  const [pSynthetic, setPSynthetic] = useState(true);
  const [pCaptions, setPCaptions] = useState(true);
  const [pNotes, setPNotes] = useState(true); // lessons: free notes PDF link in the description
  const [pQBank, setPQBank] = useState(true); // lessons: paid question bank store link
  const [pChapters, setPChapters] = useState(true); // lessons: chapter timestamps in the description
  const [notesLinkBusy, setNotesLinkBusy] = useState(false);
  const [pCategory, setPCategory] = useState("24");
  const [pThumb, setPThumb] = useState("none");
  const pubInitRef = useRef<number | null>(null);
  const thumbChosenRef = useRef(false);
  // Publish title/description/tags follow the Script tab until edited here.
  const pubEditedRef = useRef(false);
  const copyMetaFromScript = () => {
    if (!data) return;
    setPTitle(data.video.title || "");
    setPDesc(data.video.description || "");
    setPTags((data.video.tags || []).join(", "));
    pubEditedRef.current = false;
  };
  useEffect(() => {
    if (data?.video.id && pubInitRef.current !== data.video.id) {
      pubInitRef.current = data.video.id;
      pubEditedRef.current = false;
      thumbChosenRef.current = false;
      setPThumb(data.video.thumbnail_url ? "generated" : "firstscene");
      // Lessons are Education on YouTube.
      setPCategory(data.video.kind === "lesson" && data.lesson_format !== "story" ? "27" : "24");
    }
    if (data && !pubEditedRef.current) {
      setPTitle(data.video.title || "");
      setPDesc(data.video.description || "");
      setPTags((data.video.tags || []).join(", "));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data?.video.id, data?.video.title, data?.video.description, (data?.video.tags || []).join(",")]);
  // Auto-generated thumbnail (after render or via the button above) becomes
  // the publish default unless the user explicitly picked another option.
  useEffect(() => {
    if (data?.video.thumbnail_url && !thumbChosenRef.current) setPThumb("generated");
  }, [data?.video.thumbnail_url]);
  const tagsTotal = pTags
    .split(",")
    .map((t) => t.trim())
    .filter(Boolean)
    .reduce((a, t) => a + t.length + 2, 0);

  const loadPublish = useCallback(async () => {
    try {
      const channelId = data?.video.channel_id;
      const [cRes, pRes] = await Promise.all([
        fetch(`${API}/publish/connections`, { cache: "no-store" }),
        fetch(`${API}/publish/video/${videoId}/status`, { cache: "no-store" }),
      ]);
      if (cRes.ok) {
        const all: ConnLite[] = await cRes.json();
        setYtConn(
          all.find((c) => c.platform === "youtube" && c.channel_id === channelId) || null
        );
      }
      if (pRes.ok) setPubs(await pRes.json());
    } catch {
      /* panel is best-effort */
    }
  }, [data?.video.channel_id, videoId]);

  useEffect(() => {
    if (data?.video.channel_id) loadPublish();
  }, [data?.video.channel_id, loadPublish]);

  const pubBusy = pubs.some((p) => p.status === "queued" || p.status === "uploading");
  usePolling(loadPublish, 8000, pubBusy);

  // Shared by the Publish button and the wizard's publish step.
  // "schedule" = upload private now, YouTube makes it public at publish_at.
  const publishBody = () => {
    let publish_at: string | null = null;
    if (privacySel === "schedule") {
      const when = pSchedule ? new Date(pSchedule) : null;
      if (!when || isNaN(when.getTime()))
        throw new Error("Pick a date and time to schedule the video");
      if (when.getTime() < Date.now() + 15 * 60 * 1000)
        throw new Error("Scheduled time must be at least 15 minutes from now");
      publish_at = when.toISOString();
    }
    return JSON.stringify({
      privacy: privacySel === "schedule" ? "private" : privacySel,
      publish_at,
      title: pTitle,
      description: pDesc,
      tags: pTags.split(",").map((t) => t.trim()).filter(Boolean),
      made_for_kids: pKids,
      contains_synthetic_media: pSynthetic,
      captions: pCaptions,
      category_id: pCategory,
      thumbnail_choice: pThumb,
      notes_link:
        pNotes &&
        data?.video?.kind === "lesson" &&
        data?.lesson_language === "en-IN" &&
        !!data?.lesson_notes?.public_ready,
      qbank_link: pQBank && data?.video?.kind === "lesson" && !!data?.lesson_qbank?.store_url,
      chapters: pChapters && data?.video?.kind === "lesson" && (data?.lesson_chapters?.length ?? 0) > 0,
    });
  };

  const publishToYouTube = async () => {
    setError(null);
    setPublishing(true);
    try {
      const res = await fetch(`${API}/publish/video/${videoId}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: publishBody(),
      });
      if (!res.ok) {
        let msg = `Publish failed (${res.status})`;
        try {
          const b = await res.json();
          if (b?.detail) msg = String(b.detail);
        } catch {}
        throw new Error(msg);
      }
      await loadPublish();
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Publish failed");
    } finally {
      setPublishing(false);
    }
  };

  const [renderModalOpen, setRenderModalOpen] = useState(false);
  const [ovItems, setOvItems] = useState<OverlayItem[]>([]);
  const ovInitForRef = useRef<number | null>(null);
  const [musicEnabled, setMusicEnabled] = useState(true);
  const [socialShots, setSocialShots] = useState(true);
  const isLessonVideo = data?.video?.kind === "lesson";
  // Web series episodes are lesson-shaped but have no board, teacher, maths or notes.
  const isBoardLesson = isLessonVideo && data?.lesson_format !== "story";
  // Scenes whose newly revealed line was flagged by the maths check.
  const mathIssueKeys = new Set((data?.lesson_check?.issues || []).map((i) => `${i.slide}:${i.item + 1}`));
  const slideKey = (raw: string | null | undefined) => {
    try {
      const sp = JSON.parse(raw || "{}");
      return `${sp.slide}:${sp.reveal}`;
    } catch {
      return "";
    }
  };
  useEffect(() => {
    if (isLessonVideo) setSocialShots(false);
  }, [isLessonVideo]);
  const [shotsCount, setShotsCount] = useState("");
  const [burnLabel, setBurnLabel] = useState(true);
  const [burnSubs, setBurnSubs] = useState(false);

  const openRenderModal = () => {
    if (!data) return;
    const fromVideo = legacyToItems(data.video);
    const fromChannel = legacyToItems({
      overlay_type: channelOverlay.type,
      overlay_text: channelOverlay.text,
      overlay_image_url: channelOverlay.image_url,
      overlay_position: channelOverlay.position,
      overlay_playlist: channelOverlay.playlist,
    });
    setMusicEnabled(
      data.video.music_enabled ?? Boolean(data.video.music_url || channelMusicUrl)
    );
    setMusicVolPct(
      (prev) => prev ?? Math.round((data.video.music_volume ?? 0.22) * 100)
    );
    setRenderModalOpen(true);
  };

  const uploadOverlayImage = async (file: File): Promise<string> => {
    const fd = new FormData();
    fd.append("file", file);
    const res = await fetch(`${API}/videos/${videoId}/overlay-image`, {
      method: "POST",
      body: fd,
    });
    if (!res.ok) throw new Error(`Upload failed (${res.status})`);
    const v = await res.json();
    return v.overlay_image_url || "";
  };

  const confirmRender = async () => {
    setError(null);
    const patchRes = await fetch(`${API}/videos/${videoId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        music_enabled: musicEnabled,
        music_volume: (musicVolPct ?? 22) / 100,
      }),
    });
    if (!patchRes.ok) {
      setError(`Overlay save failed (${patchRes.status})`);
      return;
    }
    setRenderModalOpen(false);
    await renderVideo({
      social_shots: socialShots,
      shots_count: shotsCount ? Number(shotsCount) : 0,
      burn_part_label: burnLabel,
      burn_subs: burnSubs,
    });
  };

  // --- Auto-pipeline wizard: Scenes -> Voice -> Visuals -> Video ---
  // Channel settings apply automatically (voice resolution, style lock,
  // music/watermark/ads defaults all resolve server-side from the channel).
  const [wizSource, setWizSource] = useState<"ai" | "fetch">("ai");
  const [wizRunning, setWizRunning] = useState(false);
  const [wizStep, setWizStep] = useState<string | null>(null);
  const [wizMsg, setWizMsg] = useState<string | null>(null);
  const wizStepStartRef = useRef(0);
  // 1-second clock for live step timers (only ticks while something runs).
  const [nowTick, setNowTick] = useState(() => Date.now());
  const wizStopRef = useRef(false);
  const [wizPct, setWizPct] = useState<number | null>(null);
  const [wizAutoPublish, setWizAutoPublish] = useState(false);
  const fmtStepDur = (s: number) => {
    const sec = Math.round(s);
    return sec < 60 ? `${sec}s` : `${Math.floor(sec / 60)}m ${String(sec % 60).padStart(2, "0")}s`;
  };
  useEffect(() => {
    if (!wizRunning && !busy) return;
    setNowTick(Date.now());
    const t = setInterval(() => setNowTick(Date.now()), 1000);
    return () => clearInterval(t);
  }, [wizRunning, busy]);
  // Start a pipeline step: fresh timer and % for this step only.
  const startWizStep = (key: string, msg: string) => {
    wizStepStartRef.current = Date.now();
    setWizStep(key);
    setWizPct(null);
    setWizMsg(msg);
  };
  // Pipeline step -> job types that do its work.
  const STEP_JOBS: Record<string, string[]> = {
    scenes: ["script"],
    voice: ["voice"],
    visual: ["slides", "visual", "visual_ai"],
    render: ["render"],
    publish: ["publish"],
  };
  // Time + % for a stepper chip: live for the running step, else the last job's duration.
  const stepTiming = (key: string): { text: string; live: boolean } => {
    if (wizRunning && wizStep === key) {
      const el = (nowTick - wizStepStartRef.current) / 1000;
      return { text: `${fmtStepDur(Math.max(0, el))}${wizPct != null ? ` · ${wizPct}%` : ""}`, live: true };
    }
    const j = data?.jobs.find((x) => STEP_JOBS[key]?.includes(x.type));
    if (!j?.created_at) return { text: "", live: false };
    const t0 = Date.parse(j.created_at);
    if (j.status === "running" || j.status === "queued") {
      const el = Math.max(0, (nowTick - t0) / 1000);
      const what = j.status === "queued" ? "waiting" : j.progress != null ? `${j.progress}%` : "";
      return { text: `${fmtStepDur(el)}${what ? ` · ${what}` : ""}`, live: true };
    }
    if (j.status === "done" && j.finished_at) {
      return { text: `took ${fmtStepDur(Math.max(0, (Date.parse(j.finished_at) - t0) / 1000))}`, live: false };
    }
    if (j.status === "failed") return { text: "failed", live: false };
    return { text: "", live: false };
  };

  const wizScenesDone = (data?.scenes.length || 0) > 0;
  const wizVoiceDone = wizScenesDone && !!data && data.scenes.every((s) => s.audio_url);
  const wizVisualDone = wizScenesDone && !!data && data.scenes.every((s) => s.visual_url);
  const wizRenderDone = !!data?.video.final_url;
  const wizPublishDone = pubs.some((p) => p.status === "done");
  const wizPartial =
    wizScenesDone && !(wizVoiceDone && wizVisualDone && wizRenderDone && wizPublishDone);

  const pollJobWizard = async (
    jobId: number,
    label: string,
    onProgress?: (j: Job) => void
  ) => {
    const deadline = Date.now() + 1000 * 60 * 120;
    while (Date.now() < deadline) {
      if (wizStopRef.current)
        throw new Error("Pipeline stopped by you — finished steps are kept; use the step buttons below to continue anytime");
      const res = await fetch(`${API}/jobs/${jobId}`, { cache: "no-store" });
      if (res.ok) {
        const j = await res.json();
        if (onProgress) onProgress(j);
        if (j.status === "done") return;
        if (j.status === "failed")
          throw new Error(`${label} failed: ${j.error || "see Jobs log"}`);
        if (j.status === "cancelled")
          throw new Error(`${label} was cancelled`);
      }
      await new Promise((r) => setTimeout(r, 3000));
    }
    throw new Error(`${label} still not finished after 2h — check the Jobs list`);
  };

  const publishViaWizard = async (): Promise<string> => {
    const res = await fetch(`${API}/publish/video/${videoId}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: publishBody(),
    });
    if (!res.ok) {
      let msg = `Publish failed (${res.status})`;
      try {
        const b = await res.json();
        if (b?.detail) msg = String(b.detail);
      } catch {}
      throw new Error(msg);
    }
    const { job_id, publication_id } = await res.json();
    setWizMsg(`🚀 Publishing to YouTube… job #${job_id}`);
    await pollJobWizard(job_id, "YouTube publish", (j) => {
      if (j.progress != null) {
        setWizPct(j.progress);
        setWizMsg(`🚀 Publishing to YouTube… ${j.progress}% (job #${job_id})`);
      }
    });
    const rows = await (
      await fetch(`${API}/publish/video/${videoId}/status`, { cache: "no-store" })
    ).json();
    const dp = (rows || []).find((p: PubLite) => p.id === publication_id);
    return dp?.url || "done";
  };

  const runPublishStep = async () => {
    if (!ytConn) return;
    wizStopRef.current = false;
    setWizRunning(true);
    setWizMsg(null);
    setError(null);
    startWizStep("publish", "🚀 Publishing to YouTube…");
    try {
      const url = await publishViaWizard();
      setWizMsg(`✓ Published: ${url}`);
    } catch (e) {
      setWizMsg(`⏹ ${e instanceof Error ? e.message : "Publish stopped"}`);
    } finally {
      setWizRunning(false);
      setWizStep(null);
      setWizPct(null);
      loadPublish();
      load();
    }
  };

  const runPipeline = async () => {
    if (!data) return;
    wizStopRef.current = false;
    setWizRunning(true);
    setWizMsg(null);
    setWizPct(null);
    setError(null);
    const pipeStart = Date.now();
    try {
      const cur = await (await fetch(`${API}/videos/${videoId}`, { cache: "no-store" })).json();
      if (!cur.scenes.some((s: Scene) => !s.audio_url)) {
        setWizMsg("🎙 Voices already done — skipping");
      } else {
        startWizStep("voice", "🎙 Starting voice generation…");
        const res = await fetch(`${API}/videos/${videoId}/voice`, { method: "POST" });
        if (!res.ok) throw new Error(`Voice request failed (${res.status})`);
        const { job_id } = await res.json();
        setWizMsg(`🎙 Generating voices (channel voice/model/pace applied)… job #${job_id}`);
        await pollJobWizard(job_id, "Voice generation", (j) => {
          if (j.progress != null) {
            setWizPct(j.progress);
            setWizMsg(`🎙 Generating voices… ${j.progress}% (job #${job_id})`);
          }
        });
        await load();
      }
      const fresh = await (await fetch(`${API}/videos/${videoId}`, { cache: "no-store" })).json();
      if (!fresh.scenes.some((s: Scene) => !s.visual_url)) {
        setWizMsg("🎨 Visuals already done — skipping");
      } else {
        startWizStep(
          "visual",
          isLessonVideo ? "📐 Starting board slides…" : "🎨 Starting visuals…"
        );
        const endpoint = wizSource === "ai" ? "generate-visuals" : "fetch-visuals";
        const res = await fetch(`${API}/videos/${videoId}/${endpoint}`, { method: "POST" });
        if (!res.ok) throw new Error(`Visual request failed (${res.status})`);
        const { job_id } = await res.json();
        const visLabel = isLessonVideo
          ? "📐 Drawing board slides (free)"
          : wizSource === "ai"
            ? "🎨 Generating visuals with AI"
            : "📸 Fetching stock photos (free)";
        setWizMsg(`${visLabel}… job #${job_id}`);
        await pollJobWizard(job_id, isLessonVideo ? "Slide drawing" : "Visual generation", (j) => {
          if (j.status === "queued") setWizMsg(`${visLabel} — waiting for the worker… job #${job_id}`);
          else if (j.progress != null) {
            setWizPct(j.progress);
            setWizMsg(`${visLabel}… ${j.progress}% (job #${job_id})`);
          }
        });
        await load();
      }
      if (data.video.final_url) {
        setWizMsg("🎬 Final video already rendered — skipping");
      } else {
        startWizStep("render", "🎬 Rendering final video (channel music, watermark & ads applied)…");
        await renderVideo({
          social_shots: socialShots,
          shots_count: shotsCount ? Number(shotsCount) : 0,
          burn_part_label: burnLabel,
          burn_subs: burnSubs,
        });
        const det = await (await fetch(`${API}/videos/${videoId}`, { cache: "no-store" })).json();
        const rj = (det.jobs || []).find(
          (j: Job) => j.type === "render" && (j.status === "running" || j.status === "queued")
        );
        if (rj)
          await pollJobWizard(rj.id, "Video generation", (j) => {
            if (j.progress != null) {
              setWizPct(j.progress);
              setWizMsg(`🎬 Rendering final video… ${j.progress}% (job #${rj.id})`);
            }
          });
        else if (!det.video.final_url) throw new Error("Render request failed — see the error above");
      }
      await load();
      if (wizAutoPublish) {
        if (!ytConn)
          throw new Error("YouTube not connected for this channel — connect on the Publish page, then Resume");
        startWizStep("publish", "🚀 Publishing to YouTube…");
        const pubUrl = await publishViaWizard();
        await loadPublish();
        await load();
        setWizMsg(
          `✓ Pipeline complete in ${fmtStepDur((Date.now() - pipeStart) / 1000)} — published: ${pubUrl}`
        );
        return;
      }
      setWizMsg(
        `✓ Pipeline complete in ${fmtStepDur((Date.now() - pipeStart) / 1000)} — final video + social shots are ready in the Output tab`
      );
    } catch (e) {
      setWizMsg(`⏹ ${e instanceof Error ? e.message : "Pipeline stopped"}`);
    } finally {
      setWizRunning(false);
      setWizStep(null);
      setWizPct(null);
      load();
    }
  };

  const addSceneAfter = async (afterSceneId?: number) => {
    setError(null);
    const res = await fetch(`${API}/videos/${videoId}/scenes`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ after_scene_id: afterSceneId ?? null }),
    });
    if (res.ok) await load();
    else setError(`Add scene failed (${res.status})`);
  };

  const removeScene = async (scene: Scene) => {
    if (!confirm(`Remove scene ${scene.order}? Its audio/visual will be deleted.`)) return;
    const res = await fetch(`${API}/scenes/${scene.id}`, { method: "DELETE" });
    if (res.ok) await load();
    else setError(`Remove failed (${res.status})`);
  };

  const renderVideo = async (opts?: {
    social_shots: boolean;
    shots_count: number;
    burn_part_label: boolean;
    burn_subs?: boolean;
  }) => {
    setError(null);
    const res = await fetch(`${API}/videos/${videoId}/render`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(opts || {}),
    });
    if (res.ok) {
      await load();
      return;
    }
    let msg = `Generate failed (${res.status})`;
    try {
      const b = await res.json();
      if (b?.detail) msg = String(b.detail);
    } catch {}
    setError(msg);
  };

  const uploadVisual = async (scene: Scene, file: File) => {
    // Upload through the API server (server writes to R2). The previous
    // browser-direct-to-R2 PUT silently died when bucket CORS rejected it,
    // so the scene kept its old visual. Multipart-via-API always reaches us.
    setUploadingId(scene.id);
    setError(null);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const up = await fetch(`${API}/scenes/${scene.id}/visual`, {
        method: "POST",
        body: fd,
      });
      if (!up.ok) {
        let msg = `Upload failed (${up.status})`;
        try {
          const b = await up.json();
          if (b?.detail) msg = String(b.detail);
        } catch {}
        throw new Error(msg);
      }
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Upload failed");
    } finally {
      setUploadingId(null);
    }
  };

  const fetchSceneVisual = async (sceneId: number) => {
    setError(null);
    const res = await fetch(`${API}/scenes/${sceneId}/fetch-visual`, {
      method: "POST",
    });
    if (res.ok) await load();
    else setError(`Fetch failed (${res.status})`);
  };

  const fetchAllVisuals = async () => {
    setError(null);
    const res = await fetch(`${API}/videos/${videoId}/fetch-visuals`, {
      method: "POST",
    });
    if (res.ok) await load();
    else setError(`Fetch failed (${res.status})`);
  };

  const setKind = async (scene: Scene, kind: string) => {
    setDraft(scene, { visual_kind: kind });
    const res = await fetch(`${API}/scenes/${scene.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ visual_kind: kind }),
    });
    if (!res.ok) setError(`Kind save failed (${res.status})`);
  };

  const generateSceneVisual = async (sceneId: number) => {
    setError(null);
    const res = await fetch(`${API}/scenes/${sceneId}/generate-visual`, {
      method: "POST",
    });
    if (res.ok) await load();
    else setError(`Generate failed (${res.status})`);
  };

  const parseSubs = (s: Scene) => {
    try {
      const a = JSON.parse(s.sub_visuals || "[]");
      return Array.isArray(a)
        ? a
            .filter((x) => x && x.url)
            .map((x) => ({
              url: String(x.url),
              type: String(x.type || "image"),
              prompt: String(x.prompt || ""),
              narration: String(x.narration || ""),
              words: Number(x.words || 0),
              shot: String(x.shot || ""),
            }))
        : [];
    } catch {
      return [];
    }
  };
  const subCount = (s: Scene) => parseSubs(s).length;

  const segSeconds = channelDefaults.visual_segment_seconds || 5;
  const estSceneVisuals = (s: Scene) => {
    const dur = s.audio_duration || (s.narration ? s.narration.trim().split(/\s+/).length / 2.17 : 0);
    return Math.max(1, Math.min(8, Math.ceil(dur / segSeconds)));
  };
  const estBulkImages = data
    ? data.scenes.filter((s) => !s.visual_url).reduce((acc, s) => acc + estSceneVisuals(s), 0)
    : 0;

  // --- Visual beats: per-scene split prompts the user can review/edit ---
  const SHOT_MODIFIERS = [
    "wide establishing shot",
    "medium shot",
    "close-up detail shot",
    "alternate cinematic angle",
    "dramatic view",
    "intimate detail shot",
    "overhead-style view",
    "ground-level immersive view",
  ];
  type VisualBeat = {
    prompt: string;
    narration: string;
    words: number;
    shot: string;
    enabled: boolean;
  };
  const [beatsDrafts, setBeatsDrafts] = useState<Record<number, VisualBeat[]>>({});
  const [beatsOpen, setBeatsOpen] = useState<Record<number, boolean>>({});
  const [splittingAll, setSplittingAll] = useState(false);
  const [bulkMsg, setBulkMsg] = useState<string | null>(null);
  const [renderBlock, setRenderBlock] = useState<string | null>(null);
  const fmtT = (sec: number) =>
    `${Math.floor(sec / 60)}:${String(Math.floor(sec % 60)).padStart(2, "0")}`;
  // Beat ranges as whole seconds that never share a second: 0:00–0:04, 0:05–0:09, 0:10–0:16.
  const fmtRange = (t0: number, t1: number, last: boolean) => {
    const s0 = Math.round(t0);
    const s1 = last ? Math.max(s0, Math.round(t1)) : Math.max(s0, Math.round(t1) - 1);
    return `${fmtT(s0)}–${fmtT(s1)}`;
  };

  const planBeatsFE = (scene: Scene): VisualBeat[] => {
    const base =
      draftOf(scene).visual_prompt.trim() ||
      scene.visual_prompt ||
      scene.image_keywords ||
      "";
    const dur =
      scene.audio_duration ||
      (scene.narration ? scene.narration.trim().split(/\s+/).length / 2.17 : 0);
    const n = Math.max(1, Math.min(8, Math.ceil(dur / segSeconds) || 1));
    const words = (scene.narration || "").trim().split(/\s+/).filter(Boolean);
    const size = Math.max(1, Math.ceil(words.length / n));
    const chunks: string[] = [];
    for (let i = 0; i < words.length && chunks.length < n; i += size)
      chunks.push(words.slice(i, i + size).join(" "));
    while (chunks.length < n) chunks.push("");
    return chunks.map((chunk, i) => {
      const modifier = n > 1 ? SHOT_MODIFIERS[i % SHOT_MODIFIERS.length] : "";
      let prompt = `${modifier ? modifier + ", " : ""}${base}`.trim();
      if (chunk) prompt += ` — moment being narrated: "${chunk.slice(0, 180)}"`;
      return {
        prompt,
        narration: chunk,
        words: chunk ? chunk.split(/\s+/).length : 0,
        shot: modifier,
        enabled: true,
      };
    });
  };

  const parseSavedBeats = (scene: Scene): VisualBeat[] | null => {
    try {
      const a = JSON.parse(scene.visual_beats || "null");
      if (!Array.isArray(a) || !a.length) return null;
      return a.map((b: Record<string, unknown>) => ({
        prompt: String(b.prompt || ""),
        narration: String(b.narration || ""),
        words: Number(b.words || 0),
        shot: String(b.shot || ""),
        enabled: b.enabled !== false,
      }));
    } catch {
      return null;
    }
  };

  const openBeats = (scene: Scene) => {
    setBeatsDrafts((prev) => ({
      ...prev,
      [scene.id]: prev[scene.id] ?? parseSavedBeats(scene) ?? planBeatsFE(scene),
    }));
    setBeatsOpen((prev) => ({ ...prev, [scene.id]: true }));
  };

  const saveBeats = async (scene: Scene): Promise<boolean> => {
    setError(null);
    const res = await fetch(`${API}/scenes/${scene.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ visual_beats: JSON.stringify(beatsDrafts[scene.id] || []) }),
    });
    if (!res.ok) {
      setError(`Save beats failed (${res.status})`);
      return false;
    }
    await load();
    return true;
  };

  // Bulk: auto-split every scene (that has no saved beats yet) in one go.
  // Planning is free — no images are generated until Generate/Fetch.
  const splitAllBeats = async () => {
    if (!data) return;
    const targets = data.scenes.filter((s) => estSceneVisuals(s) > 1);
    const savedCount = data.scenes.filter((s) => parseSavedBeats(s)).length;
    if (!targets.length) {
      setBulkMsg("No scenes need splitting — every scene is shorter than one visual beat.");
      return;
    }
    const resplit = savedCount > 0;
    if (
      resplit &&
      !confirm(
        `${savedCount} scene(s) already have saved visual beats. Re-split ALL ${targets.length} scene(s) and overwrite the saved beats? Your per-beat edits will be replaced by the auto-split.`
      )
    ) {
      setBulkMsg("Kept your existing saved beats — nothing changed.");
      return;
    }
    setSplittingAll(true);
    setError(null);
    let done = 0;
    for (const s of targets) {
      const res = await fetch(`${API}/scenes/${s.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ visual_beats: JSON.stringify(planBeatsFE(s)) }),
      });
      if (!res.ok) {
        setBulkMsg(`✗ Split failed at Scene ${s.order} (${res.status}) — ${done}/${targets.length} saved`);
        setSplittingAll(false);
        await load();
        return;
      }
      done++;
      setBulkMsg(`Splitting scenes into visual beats… ${done}/${targets.length}`);
    }
    setSplittingAll(false);
    setBulkMsg(
      `✓ Saved visual beats for ${done} scene(s)` +
        (resplit ? " (re-split all)" : "") +
        " — now Generate AI / Fetch all visuals to create the images."
    );
    await load();
  };

  const generateAllVisuals = async () => {
    if (
      // Lessons draw free board slides (no AI images) — no cost warning.
      !isLessonVideo &&
      estBulkImages > 30 &&
      !confirm(
        `This will generate about ${estBulkImages} AI images (a new visual every ~${segSeconds}s of narration). With a paid provider like Gemini that costs roughly ₹${Math.round(estBulkImages * 3.3)}. Continue?`
      )
    )
      return;
    setError(null);
    const res = await fetch(`${API}/videos/${videoId}/generate-visuals`, {
      method: "POST",
    });
    if (res.ok) await load();
    else setError(`Generate failed (${res.status})`);
  };

  const regenerateScript = async () => {
    if (
      !confirm(
        "Regenerate the script with Claude? Existing scenes will be replaced."
      )
    )
      return;
    const res = await fetch(`${API}/videos/${videoId}/script`, {
      method: "POST",
    });
    if (res.ok) {
      await load();
    } else {
      setError(`Regenerate failed (${res.status})`);
    }
  };

  const copyPrompt = async (sceneId: number, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedId(sceneId);
      setTimeout(() => setCopiedId(null), 1500);
    } catch {
      setError("Copy failed — select the text manually");
    }
  };

  if (loading) return <div className="p-4">Loading…</div>;
  if (!data)
    return (
      <div className="p-4">
        <p className="text-red-600">{error || "Video not found"}</p>
        <Link href="/videos" className="text-blue-600 underline">
          ← Videos
        </Link>
      </div>
    );

  const video = data.video;
  const socialManifest: {
    zip_url?: string | null;
    parts?: Array<{ index: number; label: string; url: string; duration: number; size: number }>;
  } | null = (() => {
    try {
      return JSON.parse(video.social_shots || "null");
    } catch {
      return null;
    }
  })();
  const savedAdItems = legacyToItems(video);

  const pubLabel = "text-[11px] font-bold uppercase tracking-wide text-slate-500";
  const outBtn =
    "rounded-md border border-gray-300 bg-white px-2 py-0.5 font-semibold text-slate-700 hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700";
  const outBtnSm =
    "rounded-lg border border-gray-300 bg-white px-2.5 py-1 text-xs font-semibold text-slate-700 transition hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700 disabled:opacity-50";
  const outBtnMd =
    "rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-sm font-semibold text-slate-700 transition hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700 disabled:opacity-50";

  // Thumbnail preview + generator, shown inside the Publish card right above the
  // publish button (and on its own when publishing isn't available yet).
  const factsThumb = isLessonVideo && data.lesson_format === "facts";
  const lessonThumb = isLessonVideo && (data.lesson_language === "en-IN" || factsThumb);
  const thumbTools = (
    <div className="flex flex-wrap items-start gap-2.5">
      {video.thumbnail_url && (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={absUrl(video.thumbnail_url)}
          alt="Thumbnail"
          title="Click to view full size"
          onClick={() =>
            setLightbox({ src: absUrl(video.thumbnail_url!) || "", kind: "image", caption: "Thumbnail" })
          }
          className="w-40 shrink-0 cursor-zoom-in rounded-md shadow"
        />
      )}
      <div className="min-w-48 flex-1 space-y-1">
        <div className="flex flex-wrap items-center gap-1.5">
          {lessonThumb ? (
            <>
              <input
                className="min-w-32 flex-1 rounded-lg border border-gray-300 px-2 py-1 text-sm"
                placeholder={factsThumb ? "Big words (2-3)" : "Big title (chapter)"}
                value={thumbTitle}
                onChange={(e) => setThumbTitle(e.target.value)}
                title={factsThumb ? "Huge words beside your face, e.g. BODY SHOCK or మన Body రహస్యాలు" : "Big text — the chapter name, e.g. Real Numbers"}
              />
              <input
                className="min-w-28 flex-1 rounded-lg border border-gray-300 px-2 py-1 text-sm"
                placeholder={factsThumb ? "Red tag (teaser)" : "Tag (sub-topic)"}
                value={thumbTag}
                onChange={(e) => setThumbTag(e.target.value)}
                title={factsThumb ? "Red tilted tag that teases without telling, e.g. #1 Is Unbelievable" : "Yellow tag — this video's sub-topic in 2-4 words, e.g. HCF and LCM"}
              />
            </>
          ) : (
          <input
            className="min-w-40 flex-1 rounded-lg border border-gray-300 px-2 py-1 text-xs"
            placeholder="Optional image prompt — blank = first scene visual"
            value={thumbPrompt}
            onChange={(e) => setThumbPrompt(e.target.value)}
          />
          )}
          <button
            onClick={generateThumbnail}
            disabled={thumbBusy}
            className="rounded-lg bg-gradient-to-r from-fuchsia-500 to-pink-500 px-2.5 py-1 text-xs font-bold text-white shadow-sm transition hover:opacity-90 disabled:opacity-50"
          >
            {thumbBusy ? "Composing…" : video.thumbnail_url ? "✨ Regenerate" : "✨ Generate"}
          </button>
        </div>
        <p className="text-[11px] text-gray-400">
          {factsThumb
            ? "Your face (from Channel → thumbnail photos; shocked ones first) + the #1 fact's picture + big words + red teaser — free, 1280×720, auto-made after render. Regenerate to try another of your photos."
            : lessonThumb
            ? "Exam-style: class · syllabus · subject, big chapter title, yellow sub-topic tag, the teacher and a formula — free, 1280×720, auto-made after render."
            : "Title text over the base image, 1280×720 — auto-made after render if none exists."}
        </p>
      </div>
    </div>
  );

  return (
    <div className="mx-auto w-full max-w-[1400px] p-4">
      {/* Auto-pipeline: visible on every tab — one compact stepper row */}
      <div className="mb-3 rounded-xl border border-indigo-200 bg-gradient-to-r from-indigo-50 to-violet-50 px-3 py-2">
        <div className="flex flex-wrap items-center gap-2">
          <p
            className="shrink-0 text-sm font-extrabold text-indigo-900"
            title="Channel settings apply to every step: voice uses channel voice/model/pace · visuals use the channel style lock + beat splits · video uses channel music, watermark & ads. Finished steps are skipped automatically."
          >
            ⚡ Auto-pipeline
          </p>
          <div className="flex min-w-0 flex-1 flex-wrap items-center gap-1">
            {[
              { key: "scenes", label: "Scenes", sub: wizScenesDone ? `${data?.scenes.length || 0} scenes` : "no scenes yet", done: wizScenesDone },
              { key: "voice", label: "Voice", sub: wizVoiceDone ? "all scenes voiced" : "channel voice", done: wizVoiceDone },
              { key: "visual", label: isLessonVideo ? "Slides" : "Visuals", sub: wizVisualDone ? "all scenes have visuals" : isLessonVideo ? "board slides (free)" : wizSource === "ai" ? "AI + style lock + beats" : "free stock photos", done: wizVisualDone },
              { key: "render", label: "Video", sub: wizRenderDone ? "ready in Output tab" : "render + social shots", done: wizRenderDone },
              { key: "publish", label: "Publish", sub: wizPublishDone ? "published ✓" : ytConn ? `to ${ytConn.display_name || "your channel"}` : "connect on Publish page", done: wizPublishDone },
            ].map((st, i) => {
              const timing = stepTiming(st.key);
              const running = (wizRunning && wizStep === st.key) || (timing.live && !st.done);
              const extra = timing.text;
              return (
                <span key={st.key} className="flex items-center gap-1">
                  {i > 0 && <span className="text-xs text-indigo-300">›</span>}
                  <span
                    title={`${i + 1} · ${st.label}: ${st.sub}${extra ? ` · ${extra}` : ""}`}
                    className={`inline-flex items-center gap-1 whitespace-nowrap rounded-full border px-2 py-0.5 text-xs font-semibold ${
                      running
                        ? "border-indigo-400 bg-white text-indigo-800 shadow-sm"
                        : st.done
                          ? "border-green-200 bg-green-50 text-green-800"
                          : "border-gray-200 bg-white/70 text-slate-500"
                    }`}
                  >
                    {st.done ? "✓" : running ? "⏳" : i + 1} {st.label}
                    {extra && <span className="font-normal text-gray-500">· {extra}</span>}
                  </span>
                </span>
              );
            })}
          </div>
          <div className="flex shrink-0 flex-wrap items-center gap-2">
            {isLessonVideo ? (
              <span className="rounded-md bg-emerald-50 px-2 py-1 text-xs font-bold text-emerald-700" title="Lesson videos use board slides — free, no AI images">
                📐 Board slides
              </span>
            ) : (
            <select
              value={wizSource}
              onChange={(e) => setWizSource(e.target.value as "ai" | "fetch")}
              className="rounded-md border border-gray-300 bg-white px-1.5 py-1 text-xs"
              title="Visual source used by the pipeline"
            >
              <option value="ai">🎨 AI visuals</option>
              <option value="fetch">📸 Stock photos (free)</option>
            </select>
            )}
            <label
              className="flex cursor-pointer items-center gap-1 text-xs text-slate-700"
              title="Publish automatically after render, using the privacy/metadata from the Publish tab"
            >
              <input
                type="checkbox"
                checked={wizAutoPublish}
                onChange={(e) => setWizAutoPublish(e.target.checked)}
                className="h-3.5 w-3.5"
              />
              Auto-publish
            </label>
            {wizRunning ? (
              <button
                onClick={() => {
                  wizStopRef.current = true;
                }}
                className="rounded-md border border-red-300 bg-white px-2.5 py-1 text-xs font-bold text-red-600 hover:bg-red-50"
              >
                ⏹ Stop
              </button>
            ) : (
              <button
                onClick={runPipeline}
                title={wizPartial ? "Run the remaining steps — finished steps are skipped" : "Run every step in order"}
                className="rounded-md bg-gradient-to-r from-indigo-500 to-violet-500 px-3 py-1 text-xs font-bold text-white shadow hover:opacity-90"
              >
                {wizPartial ? "▶ Resume" : "▶ Run all"}
              </button>
            )}
          </div>
        </div>
        {(wizMsg || (wizRenderDone && ytConn && !wizPublishDone && !wizRunning) || (wizRenderDone && !ytConn)) && (
          <div className="mt-1.5 flex flex-wrap items-center gap-2">
            {wizMsg && <p className="text-xs font-semibold text-indigo-800">{wizMsg}</p>}
            {wizRenderDone && ytConn && !wizPublishDone && !wizRunning && (
              <button
                onClick={runPublishStep}
                className="rounded-md bg-red-600 px-2.5 py-1 text-xs font-bold text-white hover:bg-red-700"
              >
                🚀 Publish to YouTube now
              </button>
            )}
            {wizRenderDone && !ytConn && (
              <Link href="/publish" className="text-xs font-semibold text-blue-600 underline">
                Connect YouTube to enable Publish →
              </Link>
            )}
          </div>
        )}
      </div>

      {/* Video header: row 1 = back + title, row 2 = status, channel, counts, tabs */}
      <div className="mb-3 rounded-xl border border-gray-100 bg-white px-3 py-2 shadow-sm">
        <div className="flex items-center gap-2">
          <Link
            href="/videos"
            title="All videos"
            className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-gray-200 text-sm text-slate-500 transition hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700"
          >
            ←
          </Link>
          <h1
            className="min-w-0 flex-1 truncate text-lg font-extrabold leading-snug text-slate-900"
            title={
              video.title && video.topic && video.topic.trim() !== video.title.trim()
                ? `${video.title}\nTopic: ${video.topic}`
                : video.title || video.topic
            }
          >
            {video.title || video.topic}
          </h1>
        </div>
        <div className="mt-1.5 flex flex-wrap items-center gap-x-2.5 gap-y-1.5 pl-9">
          <StatusPill status={video.status} youtubeUrl={video.youtube_url} />
          {video.kind === "lesson" && (
            <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-bold text-emerald-700" title="Board-slide lesson video">
              📐 Lesson
            </span>
          )}
          {renderProgress != null && video.status === "rendering" && (
            <span className="text-xs font-bold text-indigo-600">{renderProgress}%</span>
          )}
          {channelName && (
            <span className="inline-flex max-w-48 items-center gap-1 truncate rounded-full bg-indigo-50 px-2 py-0.5 text-xs font-bold text-indigo-700">
              📺 {channelName}
            </span>
          )}
          <span
            className="hidden text-[11px] font-semibold text-gray-400 md:inline"
            title="Scenes with a voice / with a visual"
          >
            🎧 {data.scenes.filter((s) => s.audio_url).length}/{data.scenes.length} · 🖼{" "}
            {data.scenes.filter((s) => s.visual_url).length}/{data.scenes.length}
          </span>
          <div className="ml-auto inline-flex shrink-0 gap-0.5 rounded-full border border-gray-200 bg-slate-50 p-0.5">
            {(["script", "scenes", "output", "publish"] as const).map((t) => (
              <button
                key={t}
                onClick={() => setTab(t)}
                className={`rounded-full px-3 py-1 text-xs font-bold transition ${
                  tab === t
                    ? "bg-slate-900 text-white shadow-sm"
                    : "text-slate-500 hover:bg-white hover:text-slate-800"
                }`}
              >
                {t === "script"
                  ? "📄 Script"
                  : t === "scenes"
                    ? `🎬 Scenes (${data.scenes.length})`
                    : t === "publish"
                      ? "🚀 Publish"
                      : "📤 Output"}
              </button>
            ))}
          </div>
        </div>
        {error && <p className="mt-1.5 text-sm text-red-600">{error}</p>}
      </div>

      {tab === "script" ? (
        <div className="space-y-3">
          {/* Action bar: one Save for script + title/description/tags */}
          <div className="flex flex-wrap items-center gap-2 rounded-xl border border-gray-100 bg-white px-3 py-2 shadow-sm">
            <span className="text-xs text-gray-500">
              {dScript.trim() ? dScript.trim().split(/\s+/).length : 0} words · ≈{" "}
              {fmtT((dScript.trim() ? dScript.trim().split(/\s+/).length : 0) / 2.17)} spoken ·{" "}
              {data.scenes.length} scenes
            </span>
            {savedMsg && <span className="text-xs font-semibold text-red-600">{savedMsg}</span>}
            <span className="ml-auto flex flex-wrap items-center gap-2">
              <button
                onClick={regenerateScript}
                title="Write a fresh script with Claude — existing scenes are replaced"
                className="rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-sm font-semibold text-slate-700 transition hover:border-amber-300 hover:bg-amber-50 hover:text-amber-800"
              >
                ↺ Regenerate script
              </button>
              <SaveButton
                onSave={saveScript}
                title="Saves the script, title, description and tags"
                className="rounded-lg bg-gradient-to-r from-indigo-500 to-violet-500 px-3.5 py-1.5 text-sm font-bold text-white shadow-sm shadow-indigo-500/20 transition hover:opacity-90"
              >
                💾 Save
              </SaveButton>
            </span>
          </div>

          {/* Both columns share one fixed height on large screens so the
              boxes line up; the text areas stretch to fill it and scroll. */}
          <div className="grid gap-3 lg:h-[calc(100vh-15rem)] lg:min-h-[520px] lg:grid-cols-5">
            {/* Left: narration */}
            <section className="flex min-h-0 flex-col rounded-xl border border-gray-100 bg-white p-3 shadow-sm lg:col-span-3">
              <label
                className={pubLabel}
                title="Editing the text here does not re-split scenes — regenerate the script or edit scenes individually in the Scenes tab."
              >
                📄 Narration script
              </label>
              <textarea
                className="mt-1 min-h-64 w-full flex-1 resize-none rounded-lg border border-gray-300 bg-slate-50/60 p-3 text-[17px] leading-relaxed focus:border-indigo-400 focus:outline-none focus:ring-2 focus:ring-indigo-200 lg:min-h-0"
                rows={16}
                value={dScript}
                onChange={(e) => {
                  scriptDirtyRef.current = true;
                  setDScript(e.target.value);
                }}
                placeholder={
                  video.status === "scripting" || video.status === "draft"
                    ? "Waiting for the script job…"
                    : ""
                }
              />
              <p className="mt-1 text-[11px] text-gray-400">
                Editing here doesn’t re-split scenes — edit single scenes in the Scenes tab.
              </p>
            </section>

            {/* Right: metadata + SEO */}
            <div className="flex min-h-0 flex-col gap-3 lg:col-span-2 lg:overflow-y-auto">
              <section className="space-y-2 rounded-xl border border-indigo-100 bg-indigo-50/60 p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span
                    className="text-sm font-bold text-slate-800"
                    title="Click a title to use it, then Save."
                  >
                    🚀 Viral titles + SEO
                  </span>
                  <button
                    onClick={generateSeo}
                    disabled={seoBusy}
                    className="rounded-lg bg-gradient-to-r from-indigo-500 to-violet-500 px-3 py-1.5 text-xs font-bold text-white shadow-sm transition hover:opacity-90 disabled:opacity-50"
                  >
                    {seoBusy ? "Writing…" : seoMeta ? "✨ Regenerate" : "✨ Generate"}
                  </button>
                </div>
                {seoMeta && (
                  <>
                    <div className="space-y-1">
                      {seoMeta.titles.map((t, i) => (
                        <button
                          key={i}
                          onClick={() => applyTitle(t)}
                          title="Use this title"
                          className={`block w-full rounded-md border px-2.5 py-1.5 text-left text-sm transition hover:bg-white ${
                            dTitle === t
                              ? "border-indigo-400 bg-white font-bold text-indigo-700"
                              : "border-gray-200 bg-white/70 text-slate-800"
                          }`}
                        >
                          {dTitle === t ? "✓ " : `${i + 1}. `}
                          {t}
                        </button>
                      ))}
                    </div>
                    <pre className="max-h-32 overflow-y-auto whitespace-pre-wrap rounded-md border border-gray-200 bg-white p-2 text-sm leading-relaxed text-slate-700">
                      {seoMeta.description}
                    </pre>
                    <button
                      onClick={applyDescription}
                      title={`Tags: ${seoMeta.tags.join(", ")}`}
                      className="rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-xs font-semibold hover:border-indigo-300 hover:text-indigo-700"
                    >
                      Apply description + {seoMeta.tags.length} tags
                    </button>
                  </>
                )}
              </section>

              <section className="flex min-h-0 flex-1 flex-col gap-2.5 rounded-xl border border-gray-100 bg-white p-3 shadow-sm">
                <div>
                  <div className="flex items-center justify-between">
                    <label className={pubLabel}>Title</label>
                    <span className={`text-xs ${dTitle.length > 100 ? "font-bold text-red-600" : "text-gray-400"}`}>
                      {dTitle.length}/100
                    </span>
                  </div>
                  <Input
                    className="w-full rounded-md border border-gray-300 px-2.5 py-1.5 text-lg"
                    value={dTitle}
                    onChange={(e) => {
                      scriptDirtyRef.current = true;
                      setDTitle(e.target.value);
                    }}
                    placeholder="Video title"
                  />
                </div>
                <div className="flex min-h-0 flex-1 flex-col">
                  <div className="flex items-center justify-between">
                    <label className={pubLabel}>Description</label>
                    <span className={`text-xs ${dDescription.length > 5000 ? "font-bold text-red-600" : "text-gray-400"}`}>
                      {dDescription.length}/5000
                    </span>
                  </div>
                  <textarea
                    className="min-h-28 w-full flex-1 resize-none rounded-lg border border-gray-300 bg-slate-50/60 p-2 text-[17px] leading-relaxed focus:border-indigo-400 focus:outline-none focus:ring-2 focus:ring-indigo-200"
                    rows={8}
                    value={dDescription}
                    onChange={(e) => {
                      scriptDirtyRef.current = true;
                      setDDescription(e.target.value);
                    }}
                  />
                </div>
                <div>
                  <div className="flex items-center justify-between">
                    <label className={pubLabel}>Tags · comma-separated</label>
                    <span
                      className={`text-xs ${
                        dTags.split(",").map((t) => t.trim()).filter(Boolean).reduce((a, t) => a + t.length + 2, 0) > 500
                          ? "font-bold text-red-600"
                          : "text-gray-400"
                      }`}
                    >
                      {dTags.split(",").map((t) => t.trim()).filter(Boolean).reduce((a, t) => a + t.length + 2, 0)}/500
                    </span>
                  </div>
                  <Input
                    value={dTags}
                    onChange={(e) => {
                      scriptDirtyRef.current = true;
                      setDTags(e.target.value);
                    }}
                    placeholder="telugu, documentary, isro"
                  />
                </div>
              </section>
            </div>
          </div>
        </div>
      ) : tab === "output" ? (
        <div className="space-y-3">
          {/* 1 · The videos */}
          <div className="rounded-xl border border-gray-100 bg-white p-4 shadow-sm">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-base font-extrabold text-slate-900">🎬 Generated video</h3>
              {!busy && (
                <button
                  onClick={openRenderModal}
                  title="Re-render after changing scenes, music, watermark or ads"
                  className="rounded-lg bg-gradient-to-r from-indigo-500 to-violet-500 px-3.5 py-1.5 text-sm font-bold text-white shadow-md shadow-indigo-500/25 transition hover:opacity-90"
                >
                  🎬 {video.final_url ? "Re-generate video" : "Generate Video"}
                </button>
              )}
            </div>
            {video.final_url ? (
              <div className="flex flex-wrap items-start gap-5">
                <div className="w-full max-w-2xl">
                  <video
                    controls
                    preload="metadata"
                    src={absUrl(video.final_url)}
                    className="aspect-video w-full rounded-lg bg-black shadow-sm"
                  />
                  <div className="mt-2 flex flex-wrap items-center gap-1.5 text-xs">
                    <span className="mr-1 font-bold text-slate-700">Final 16:9</span>
                    <button
                      type="button"
                      onClick={() =>
                        setLightbox({ src: absUrl(video.final_url!) || "", kind: "video", caption: "Final (16:9)" })
                      }
                      className={outBtn}
                      title="Watch in a large player"
                    >
                      🔍 Large view
                    </button>
                    <a
                      href={`${absUrl(video.final_url)}?download=1&name=video-${video.id}.mp4`}
                      download
                      className={outBtn}
                      title="Save the final video to your computer"
                    >
                      ⬇ Download video
                    </a>
                    {video.subtitles_url && (
                      <a
                        href={absUrl(video.subtitles_url)}
                        download="subtitles.srt"
                        className={outBtn}
                        title="Exact script text timed to the voice — uploaded to YouTube as captions when you publish"
                      >
                        💬 subtitles.srt
                      </a>
                    )}
                  </div>
                </div>
                {video.short_url && (
                  <div className="w-44">
                    <video
                      controls
                      preload="metadata"
                      src={absUrl(video.short_url)}
                      className="aspect-[9/16] w-44 rounded-lg bg-black shadow-sm"
                    />
                    <div className="mt-2 flex flex-wrap items-center gap-1.5 text-xs">
                      <span className="mr-1 font-bold text-slate-700">Short 9:16</span>
                      <button
                        type="button"
                        onClick={() =>
                          setLightbox({ src: absUrl(video.short_url!) || "", kind: "video", caption: "Short (9:16)" })
                        }
                        className={outBtn}
                        title="Watch in a large player"
                      >
                        🔍
                      </button>
                      <a href={absUrl(video.short_url)} download className={outBtn} title="Download short.mp4">
                        ⬇
                      </a>
                    </div>
                  </div>
                )}
              </div>
            ) : (
              <p className="text-sm text-gray-500">
                {busy
                  ? "Generating… this tab updates automatically."
                  : "No video generated yet. Every scene needs voice + visual, then click Generate Video."}
              </p>
            )}
          </div>

          {/* 2 · Ads + music, side by side */}
          <div className="grid gap-3 lg:grid-cols-2">
            <section className="rounded-xl border border-gray-100 bg-white p-3 shadow-sm">
              <h4
                className="mb-1.5 text-sm font-extrabold text-slate-800"
                title="The saved playlist is used by ➕ Add to video (quick) and by Generate Video. ➖ Remove restores the clean master instantly."
              >
                📢 Advertisement playlist
              </h4>
              <OverlayPlaylistEditor
                items={ovItems}
                onChange={setOvItems}
                onUploadImage={uploadOverlayImage}
              />
              <div className="mt-2 flex flex-wrap items-center gap-1.5">
                <SaveButton onSave={saveAdPlaylist} className={outBtnSm}>
                  💾 Save
                </SaveButton>
                <button
                  onClick={() => quickOverlay("apply")}
                  disabled={overlayBusy || !video.final_url}
                  className="rounded-lg bg-gradient-to-r from-indigo-500 to-violet-500 px-2.5 py-1 text-xs font-bold text-white shadow-sm transition hover:opacity-90 disabled:opacity-50"
                  title="Saves the playlist, then burns it onto the finished videos in seconds — without regenerating the whole video"
                >
                  {overlayBusy ? "Working…" : "➕ Add to video"}
                </button>
                <button
                  onClick={() => quickOverlay("remove")}
                  disabled={overlayBusy || !video.final_url}
                  className="rounded-lg border border-red-300 px-2.5 py-1 text-xs font-semibold text-red-600 hover:bg-red-50 disabled:opacity-50"
                  title="Restores the clean master instantly"
                >
                  ➖ Remove
                </button>
              </div>
            </section>

            <section className="space-y-2 rounded-xl border border-gray-100 bg-white p-3 shadow-sm">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h4
                  className="text-sm font-extrabold text-slate-800"
                  title="Music loops automatically and ducks under the narration."
                >
                  🎵 Background music
                </h4>
                <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-600">
                  {video.music_url ? "this video's track" : channelMusicUrl ? "channel default" : "none · voice only"}
                </span>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {(video.music_url || channelMusicUrl) && (
                  <audio
                    controls
                    src={absUrl(video.music_url || channelMusicUrl || "")}
                    className="h-7 min-w-0 flex-1"
                  />
                )}
                <label className={`${outBtnSm} cursor-pointer`}>
                  ⬆ {video.music_url ? "Replace" : "Upload"}
                  <input
                    type="file"
                    accept="audio/*"
                    className="hidden"
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      if (f) uploadVideoMusic(f);
                      e.target.value = "";
                    }}
                  />
                </label>
                {video.music_url && (
                  <button
                    onClick={removeVideoMusic}
                    title="Remove this video's track and fall back to the channel default"
                    className="rounded-lg border border-red-300 px-2 py-1 text-xs text-red-600 hover:bg-red-50"
                  >
                    ✕
                  </button>
                )}
              </div>
              <div className="flex flex-wrap items-center gap-2 text-sm">
                <span className="text-xs font-bold uppercase tracking-wide text-slate-500">Volume</span>
                <input
                  type="range"
                  min={0}
                  max={100}
                  value={musicVolPct ?? 22}
                  onChange={(e) => setMusicVolPct(Number(e.target.value))}
                  className="min-w-24 flex-1"
                />
                <span
                  className={`w-10 text-right font-semibold ${
                    (musicVolPct ?? 22) < 10 ? "text-amber-600" : "text-slate-700"
                  }`}
                  title={
                    (musicVolPct ?? 22) < 10
                      ? "Very low — music will be nearly inaudible. Recommended 20–40%."
                      : "Recommended 20–40%"
                  }
                >
                  {musicVolPct ?? 22}%
                </span>
                <SaveButton onSave={saveMusicVolume} className={outBtnSm}>
                  💾 Save
                </SaveButton>
              </div>
              {(musicVolPct ?? 22) < 10 && (
                <p className="text-xs font-semibold text-amber-600">
                  ⚠️ Very low — music will be nearly inaudible. Recommended: 20–40%.
                </p>
              )}
              <div className="flex flex-wrap items-center gap-2">
                <button
                  onClick={() => quickRemix("add")}
                  disabled={remixing || !video.final_url}
                  className="rounded-lg bg-gradient-to-r from-emerald-500 to-teal-500 px-2.5 py-1 text-xs font-bold text-white shadow-sm transition hover:opacity-90 disabled:opacity-50"
                  title="Applies the track/volume above to the generated videos in seconds — without regenerating the whole video"
                >
                  {remixing ? "Remixing…" : "🎵 Add to video"}
                </button>
                <button
                  onClick={() => quickRemix("remove")}
                  disabled={remixing || !video.final_url}
                  className="rounded-lg border border-red-300 px-2.5 py-1 text-xs font-semibold text-red-600 hover:bg-red-50 disabled:opacity-50"
                  title="Rebuilds a voice-only soundtrack in seconds"
                >
                  🔇 Remove
                </button>
              </div>
              <div className="flex flex-wrap items-center gap-2 border-t border-gray-100 pt-2">
                <input
                  className="min-w-40 flex-1 rounded-lg border border-gray-300 px-2.5 py-1 text-xs"
                  placeholder="Mood — e.g. tense documentary drone"
                  value={musicQuery}
                  onChange={(e) => setMusicQuery(e.target.value)}
                />
                <button onClick={fetchVideoMusic} disabled={fetchingMusic} className={outBtnSm}>
                  {fetchingMusic ? "Fetching…" : "Fetch"}
                </button>
                <button
                  onClick={() => setMusicPickerOpen((v) => !v)}
                  className="rounded-lg border border-indigo-200 bg-indigo-50 px-2.5 py-1 text-xs font-bold text-indigo-700 hover:bg-indigo-100"
                >
                  {musicPickerOpen ? "Close library" : "📚 Library / Generate"}
                </button>
              </div>
              {musicPickerOpen && (
                <MusicPicker
                  onUseUrl={(url) => useMusicUrlForVideo(url)}
                  onGenerate={(mood, secs) => generateMusicForVideo(mood, secs)}
                />
              )}
            </section>
          </div>

          {/* 3 · Social shots */}
          {socialManifest?.parts && socialManifest.parts.length > 0 && (
            <div className="rounded-xl border border-gray-100 bg-white p-4 shadow-sm">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h4
                  className="text-sm font-extrabold text-slate-800"
                  title="Vertical 9:16, each ≤60s. Upload in Part order: full video on YouTube, shots as Shorts / Facebook & Instagram Reels."
                >
                  📱 Social shots · {socialManifest.parts.length} part(s)
                </h4>
                {socialManifest.zip_url && (
                  <a href={absUrl(socialManifest.zip_url)} download className={outBtnMd}>
                    ⬇ All shots (.zip)
                  </a>
                )}
              </div>
              <div className="mt-3 flex flex-wrap gap-3">
                {socialManifest.parts.map((p) => (
                  <div key={p.index} className="w-32 overflow-hidden rounded-lg border bg-white shadow-sm">
                    <video
                      controls
                      preload="metadata"
                      src={absUrl(p.url)}
                      className="aspect-[9/16] w-full bg-black object-cover"
                    />
                    <div className="flex items-center justify-between gap-1 px-2 py-1.5">
                      <span className="min-w-0 truncate text-xs font-bold" title={p.label}>
                        {p.label}{" "}
                        <span className="font-normal text-gray-400">· {fmtT(p.duration)}</span>
                      </span>
                      <span className="flex shrink-0 items-center gap-0.5">
                        <button
                          type="button"
                          onClick={() => setLightbox({ src: absUrl(p.url) || "", kind: "video", caption: p.label })}
                          className="rounded px-1 py-0.5 text-xs hover:bg-gray-100"
                          title="Large view"
                        >
                          🔍
                        </button>
                        <a
                          href={absUrl(p.url)}
                          download={`${p.label}.mp4`}
                          className="rounded px-1 py-0.5 text-xs hover:bg-gray-100"
                          title="Download"
                        >
                          ⬇
                        </a>
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      ) : tab === "publish" ? (
        <div className="space-y-3">
          <div className="rounded-xl border border-red-100 bg-red-50/40 p-3">
            <h3 className="flex flex-wrap items-center justify-between gap-2 font-bold">
              <span className="flex flex-wrap items-center gap-3">
                <span>🚀 Publish to YouTube</span>
                {video.final_url && ytConn && (
                  <button
                    onClick={publishToYouTube}
                    disabled={publishing || pubBusy}
                    title="Progress shows in Jobs below. Add end screens/cards in YouTube Studio afterwards (link appears below)."
                    className="rounded-lg bg-red-600 px-4 py-1.5 text-sm font-bold text-white shadow-sm hover:bg-red-700 disabled:opacity-50"
                  >
                    {publishing
                      ? "Starting…"
                      : privacySel === "schedule"
                        ? "🗓 Upload & schedule"
                        : "▶ Publish video"}
                  </button>
                )}
              </span>
              {ytConn && (
                <span className="rounded-full bg-white px-2.5 py-1 text-xs font-bold text-red-700 shadow-sm">
                  📺 {ytConn.display_name || ytConn.external_id}
                </span>
              )}
            </h3>
            {!video.final_url ? (
              <p className="mt-1 text-sm text-gray-500">
                Generate the final video first — publishing uploads the 16:9 video only
                (Shorts: download the social shots above and upload manually).
              </p>
            ) : ytConn ? (
              <>
                <div className="mt-3 grid gap-4 lg:grid-cols-5">
                  {/* Left: what viewers see */}
                  <div className="space-y-3 rounded-lg border border-gray-100 bg-white p-3 lg:col-span-3">
                    <div>
                      <div className="flex items-center justify-between gap-2">
                        <label className={pubLabel}>Title</label>
                        <button
                          type="button"
                          onClick={copyMetaFromScript}
                          className="ml-auto rounded-md border border-gray-300 bg-white px-2 py-0.5 text-xs font-semibold text-slate-600 hover:border-indigo-300 hover:text-indigo-700"
                          title="Fill title, description and tags from the Script tab (replaces edits made here)"
                        >
                          ↻ Copy from Script tab
                        </button>
                        <span className={`text-xs ${pTitle.length > 100 ? "font-bold text-red-600" : "text-gray-400"}`}>
                          {pTitle.length}/100
                        </span>
                      </div>
                      <Input className="w-full rounded-md border border-gray-300 px-2.5 py-1.5 text-lg" value={pTitle} onChange={(e) => { pubEditedRef.current = true; setPTitle(e.target.value); }} />
                    </div>
                    <div>
                      <div className="flex items-center justify-between">
                        <label className={pubLabel}>Description</label>
                        <span className={`text-xs ${pDesc.length > 5000 ? "font-bold text-red-600" : "text-gray-400"}`}>
                          {pDesc.length}/5000
                        </span>
                      </div>
                      <textarea
                        className="w-full resize-y rounded-md border border-gray-300 p-2 text-[17px] leading-relaxed"
                        rows={7}
                        value={pDesc}
                        onChange={(e) => {
                          pubEditedRef.current = true;
                          setPDesc(e.target.value);
                        }}
                      />
                    </div>
                    <div>
                      <div className="flex items-center justify-between">
                        <label className={pubLabel} title="Overlong lists are trimmed automatically to YouTube's 500-char limit">
                          Tags (comma-separated) ⓘ
                        </label>
                        <span className={`text-xs ${tagsTotal > 500 ? "font-bold text-red-600" : "text-gray-400"}`}>
                          {tagsTotal}/500
                        </span>
                      </div>
                      <Input value={pTags} onChange={(e) => { pubEditedRef.current = true; setPTags(e.target.value); }} />
                    </div>
                  </div>

                  {/* Right: settings */}
                  <div className="space-y-3 rounded-lg border border-gray-100 bg-white p-3 text-sm lg:col-span-2">
                    <div>
                      <p className={pubLabel}>When &amp; visibility</p>
                      <div className="mt-1 flex flex-wrap items-center gap-2">
                        <div className="inline-flex overflow-hidden rounded-lg border border-gray-300 text-xs font-semibold">
                          <button
                            type="button"
                            onClick={() => {
                              if (privacySel === "schedule") setPrivacySel("private");
                            }}
                            className={`px-3 py-1.5 ${privacySel !== "schedule" ? "bg-slate-800 text-white" : "bg-white text-slate-700 hover:bg-gray-50"}`}
                          >
                            ▶ Now
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setPrivacySel("schedule");
                              if (!pSchedule) setPSchedule(defaultScheduleSlot());
                            }}
                            className={`border-l border-gray-300 px-3 py-1.5 ${privacySel === "schedule" ? "bg-blue-600 text-white" : "bg-white text-slate-700 hover:bg-gray-50"}`}
                          >
                            🗓 Schedule
                          </button>
                        </div>
                        {privacySel === "schedule" ? (
                          <input
                            type="datetime-local"
                            value={pSchedule}
                            min={toLocalInput(new Date(Date.now() + 15 * 60 * 1000))}
                            onChange={(e) => setPSchedule(e.target.value)}
                            className="rounded-md border border-gray-300 px-2 py-1 text-xs"
                            title="Goes public at this time (your local time). Uploads now as private; must be at least 15 minutes ahead."
                          />
                        ) : (
                          <select
                            value={privacySel}
                            onChange={(e) => setPrivacySel(e.target.value)}
                            className="rounded-md border border-gray-300 px-2 py-1 text-xs"
                          >
                            <option value="private">🔒 Private (only you)</option>
                            <option value="unlisted">🔗 Unlisted</option>
                            <option value="public">🌐 Public</option>
                          </select>
                        )}
                      </div>
                      {privacySel === "schedule" && (
                        <p className="mt-1 text-[11px] text-gray-400">
                          Goes public at this local time · uploads as private until then
                        </p>
                      )}
                    </div>
                    <div className="grid grid-cols-2 gap-2">
                      <label>
                        <span className={pubLabel}>Category</span>
                        <select
                          value={pCategory}
                          onChange={(e) => setPCategory(e.target.value)}
                          className="mt-1 w-full rounded-md border border-gray-300 px-2 py-1 text-xs"
                        >
                          <option value="24">Entertainment</option>
                          <option value="27">Education</option>
                          <option value="1">Film &amp; Animation</option>
                          <option value="22">People &amp; Blogs</option>
                          <option value="26">Howto &amp; Style</option>
                        </select>
                      </label>
                      <label>
                        <span className={pubLabel}>Audience</span>
                        <select
                          value={pKids ? "kids" : "notkids"}
                          onChange={(e) => setPKids(e.target.value === "kids")}
                          className="mt-1 w-full rounded-md border border-gray-300 px-2 py-1 text-xs"
                        >
                          <option value="notkids">Not made for kids</option>
                          <option value="kids">Made for kids</option>
                        </select>
                        {isBoardLesson && (
                          <span className="mt-0.5 block text-[11px] leading-snug text-gray-400">
                            Class 6–10 lessons: <b>Not made for kids</b> (keeps comments, notifications and playlists on)
                          </span>
                        )}
                      </label>
                    </div>
                    <div className="space-y-1.5 rounded-md bg-slate-50 p-2">
                      <label
                        className="flex cursor-pointer items-center gap-2 text-xs text-slate-700"
                        title="Same as YouTube Studio's 'Altered content: Yes'. YouTube requires this for realistic AI content; leaving it on is the safe default. Untick only if nothing in the video is AI-generated."
                      >
                        <input
                          type="checkbox"
                          checked={pSynthetic}
                          onChange={(e) => setPSynthetic(e.target.checked)}
                          className="h-4 w-4"
                        />
                        <span>
                          <b>AI content disclosure</b> (altered/synthetic) ⓘ
                        </span>
                      </label>
                      <label
                        className="flex cursor-pointer items-center gap-2 text-xs text-slate-700"
                        title="Exact script text as switchable captions (helps search too). Uses 400 extra API quota units per publish."
                      >
                        <input
                          type="checkbox"
                          checked={pCaptions}
                          onChange={(e) => setPCaptions(e.target.checked)}
                          className="h-4 w-4"
                        />
                        <span>
                          <b>💬 Upload subtitles as captions</b> ⓘ
                        </span>
                      </label>
                      {isLessonVideo && data.lesson_language === "en-IN" && (
                        <label
                          className={`flex items-center gap-2 text-xs text-slate-700 ${
                            data.lesson_notes?.public_ready ? "cursor-pointer" : "cursor-not-allowed opacity-60"
                          }`}
                          title="Adds '📄 Free study notes (PDF): <link>' as the first line of the description. The PDF is hosted on the public notes bucket and always shows the latest lesson (maths fixes included)."
                        >
                          <input
                            type="checkbox"
                            checked={pNotes && !!data.lesson_notes?.public_ready}
                            disabled={!data.lesson_notes?.public_ready}
                            onChange={(e) => setPNotes(e.target.checked)}
                            className="h-4 w-4"
                          />
                          <span>
                            <b>📄 Add free notes PDF link</b> to the description ⓘ
                            {!data.lesson_notes?.public_ready && (
                              <span className="ml-1 font-semibold text-amber-600">
                                — set up public notes hosting first (R2_PUBLIC_BUCKET_NAME + PUBLIC_FILES_BASE_URL)
                              </span>
                            )}
                          </span>
                        </label>
                      )}
                      {isLessonVideo && data.lesson_qbank?.store_url && (
                        <label
                          className="flex cursor-pointer items-center gap-2 text-xs text-slate-700"
                          title="Adds '📝 Question bank with full answers…: <your store link>' under the notes line at the top of the description."
                        >
                          <input
                            type="checkbox"
                            checked={pQBank}
                            onChange={(e) => setPQBank(e.target.checked)}
                            className="h-4 w-4"
                          />
                          <span>
                            <b>📝 Add question bank store link</b> to the description ⓘ
                          </span>
                        </label>
                      )}
                      {isLessonVideo && (
                        <div className="text-xs text-slate-700">
                          {data.lesson_chapters && data.lesson_chapters.length > 0 ? (
                            <>
                              <label
                                className="flex cursor-pointer items-center gap-2"
                                title="Adds '⏱ Chapters' with a timestamp for every section (above the hashtags). YouTube shows them as chapters on the progress bar and in search."
                              >
                                <input
                                  type="checkbox"
                                  checked={pChapters}
                                  onChange={(e) => setPChapters(e.target.checked)}
                                  className="h-4 w-4"
                                />
                                <span>
                                  <b>⏱ Add chapter timestamps</b> ({data.lesson_chapters.length} chapters) ⓘ
                                </span>
                              </label>
                              {pChapters && (
                                <p className="ml-6 mt-0.5 whitespace-pre-line text-[11px] leading-snug text-slate-500">
                                  {data.lesson_chapters.map((c) => `${c.t} ${c.title}`).join("\n")}
                                </p>
                              )}
                            </>
                          ) : (
                            <p className="text-[11px] text-slate-400">
                              ⏱ Chapter timestamps appear once every scene is voiced (needs 3+ sections of 10 s or more).
                            </p>
                          )}
                        </div>
                      )}
                      {pCaptions && !video.subtitles_url && (
                        <p className="text-[11px] font-semibold text-amber-600">
                          No subtitles yet — Generate Video once; until then captions are skipped.
                        </p>
                      )}
                      {pCaptions && ytConn && ytConn.can_upload_captions === false && (
                        <p className="text-[11px] font-semibold text-amber-600">
                          Captions need a one-time{" "}
                          <Link href="/publish" className="underline">
                            reconnect on the Publish page
                          </Link>
                          ; until then they&apos;re skipped.
                        </p>
                      )}
                    </div>
                    <div>
                      <div className="flex items-center justify-between gap-2">
                        <p className={pubLabel}>🖼️ Thumbnail</p>
                        <select
                          value={pThumb}
                          onChange={(e) => {
                            thumbChosenRef.current = true;
                            setPThumb(e.target.value as typeof pThumb);
                          }}
                          className="rounded-md border border-gray-300 px-2 py-1 text-xs"
                          title="Which thumbnail to upload with this publish"
                        >
                          {video.thumbnail_url && <option value="generated">Upload: generated</option>}
                          <option value="firstscene">Upload: first scene visual</option>
                          <option value="none">Upload: none (YouTube auto)</option>
                        </select>
                      </div>
                      <div className="mt-2">{thumbTools}</div>
                    </div>
                  </div>
                </div>
              </>
            ) : (
              <p className="mt-1 text-sm text-gray-600">
                YouTube isn&apos;t connected for this channel.{" "}
                <Link href="/publish" className="font-semibold text-indigo-600 hover:underline">
                  Connect on the Publish page →
                </Link>
              </p>
            )}
            {!(video.final_url && ytConn) && (
              <div className="mt-2 rounded-lg border border-fuchsia-100 bg-white p-2.5">
                <p className="mb-1.5 text-xs font-bold uppercase tracking-wide text-slate-500">🖼️ Thumbnail</p>
                {thumbTools}
              </div>
            )}
            {pubs.length > 0 && (
              <div className="mt-2 overflow-hidden rounded-lg border bg-white">
                <p className="border-b bg-slate-50 px-3 py-1 text-[10px] font-bold uppercase tracking-wide text-slate-500">
                  Publish history
                </p>
                {pubs.map((p) => (
                  <div
                    key={p.id}
                    className="flex flex-wrap items-center gap-2 border-b border-gray-50 px-3 py-1.5 text-xs last:border-b-0"
                  >
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                        p.status === "done"
                          ? "bg-green-100 text-green-800"
                          : p.status === "failed"
                            ? "bg-red-100 text-red-800"
                            : "bg-yellow-100 text-yellow-800"
                      }`}
                    >
                      {p.status}
                    </span>
                    {p.publish_at ? (
                      <span className="rounded-full bg-indigo-50 px-2 py-0.5 text-[11px] font-bold text-indigo-700">
                        🗓 {new Date(p.publish_at).getTime() > Date.now() ? "Scheduled: public" : "Went public"}{" "}
                        {new Date(p.publish_at).toLocaleString()}
                      </span>
                    ) : (
                      <span className="text-gray-500">{p.privacy}</span>
                    )}
                    {p.url && (
                      <a
                        href={p.url}
                        target="_blank"
                        rel="noreferrer"
                        className="font-semibold text-indigo-600 hover:underline"
                        title={p.url}
                      >
                        ▶ Watch
                      </a>
                    )}
                    {p.status === "done" && p.external_id && (
                      <a
                        href={`https://studio.youtube.com/video/${p.external_id}/edit`}
                        target="_blank"
                        rel="noreferrer"
                        className="font-semibold text-gray-500 hover:text-gray-700 hover:underline"
                        title="Add end screens and cards in YouTube Studio"
                      >
                        Studio ↗
                      </a>
                    )}
                    {p.error && (
                      <span className="min-w-0 flex-1 truncate text-red-600" title={p.error}>
                        {p.error}
                      </span>
                    )}
                    <span className="ml-auto text-[11px] text-gray-400">
                      {p.created_at ? new Date(p.created_at).toLocaleString() : ""}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
          {data.lesson_format === "facts" && (
            <FactShortsCard
              api={API}
              videoId={videoId}
              jobs={data.jobs}
              ytConnected={!!ytConn}
              reload={load}
              setError={(m) => setError(m)}
              setMsg={(m) => setBulkMsg(m)}
            />
          )}
        </div>
      ) : (
        <div className="space-y-3">
          {(() => {
            const total = data.scenes.length;
            const voiced = data.scenes.filter((s) => s.audio_url).length;
            const visuals = data.scenes.filter((s) => s.visual_url).length;
            const missingVoice = total - voiced;
            const missingVisual = total - visuals;
            const ready = total > 0 && missingVoice === 0 && missingVisual === 0;
            const missingList = (pred: (s: Scene) => boolean) =>
              data.scenes.filter(pred).map((s) => s.order).join(", ");
            const tryGenerateVideo = () => {
              if (ready) {
                setRenderBlock(null);
                openRenderModal();
                return;
              }
              const parts: string[] = [];
              if (total === 0) parts.push("this video has no scenes yet");
              if (missingVoice)
                parts.push(
                  `voice is not generated for scene ${missingList((s) => !s.audio_url)} — click 🎙 Generate Voice`
                );
              if (missingVisual)
                parts.push(
                  `visuals are not generated for scene ${missingList((s) => !s.visual_url)} — click ${isLessonVideo ? "📐 Generate slides" : "✨ Visuals with AI (or fetch stock photos / upload)"}`
                );
              setRenderBlock(`Can't generate the video yet: ${parts.join("; ")}.`);
            };
            const selectCls =
              "rounded-lg border border-gray-300 bg-white px-2 py-1 text-xs shadow-sm focus:border-indigo-400 focus:outline-none focus:ring-2 focus:ring-indigo-100 disabled:bg-gray-50 disabled:text-gray-400";
            const secondaryBtn =
              "rounded-lg border border-gray-300 bg-white px-2.5 py-1 text-xs font-semibold text-slate-700 transition hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700 disabled:opacity-50";
            // Bigger variants for the Voice / Visuals rows (match the lesson rows).
            const rowSelect = selectCls.replace("px-2 py-1 text-xs", "px-2.5 py-1.5 text-sm");
            const rowBtn = secondaryBtn.replace("px-2.5 py-1 text-xs", "px-3 py-1.5 text-sm");
            // One step button in the Voice → Visuals → Video sequence.
            const stepBtn = (opts: {
              n: number;
              label: string;
              done: number | null; // null = no count (the final video step)
              complete: boolean;
              onClick: () => void;
              title: string;
              accent?: boolean;
            }) => (
              <button
                onClick={opts.onClick}
                title={opts.title}
                className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-bold shadow-sm transition hover:opacity-90 ${
                  opts.accent
                    ? "bg-gradient-to-r from-indigo-500 to-violet-500 text-white shadow-indigo-500/25"
                    : opts.complete
                      ? "border border-emerald-300 bg-emerald-50 text-emerald-800"
                      : "border border-indigo-300 bg-white text-indigo-700 hover:bg-indigo-50"
                }`}
              >
                <span
                  className={`flex h-5 w-5 items-center justify-center rounded-full text-[11px] font-extrabold ${
                    opts.accent
                      ? "bg-white/25 text-white"
                      : opts.complete
                        ? "bg-emerald-500 text-white"
                        : "bg-indigo-100 text-indigo-700"
                  }`}
                >
                  {opts.complete && !opts.accent ? "✓" : opts.n}
                </span>
                {opts.label}
                {opts.done !== null && (
                  <span
                    className={`rounded-md px-1.5 py-px text-xs font-semibold ${
                      opts.complete ? "bg-emerald-100 text-emerald-700" : "bg-amber-100 text-amber-800"
                    }`}
                  >
                    ({opts.done}/{total})
                  </span>
                )}
              </button>
            );
            const arrow = <span className="text-lg font-bold text-slate-300">→</span>;
            return (
              <div className="overflow-hidden rounded-2xl border border-gray-100 bg-white shadow-sm">
                {/* Header: the three steps, in order */}
                <div className="border-b border-gray-100 bg-gradient-to-r from-slate-50 to-indigo-50/40 px-3 py-2">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <h3 className="text-base font-extrabold text-slate-900">🧰 Scene tools</h3>
                      <p className="text-xs text-slate-500">
                        Applies to all {total} scenes — fine-tune any single scene on its card below.
                      </p>
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      {stepBtn({
                        n: 1,
                        label: "🎙 Generate Voice",
                        done: voiced,
                        complete: total > 0 && missingVoice === 0,
                        onClick: generateVoice,
                        title: "Create the voiceover for every scene with its voice settings",
                      })}
                      {arrow}
                      {stepBtn({
                        n: 2,
                        label: isLessonVideo ? "📐 Generate slides" : "✨ Visuals with AI",
                        done: visuals,
                        complete: total > 0 && missingVisual === 0,
                        onClick: generateAllVisuals,
                        title: isLessonVideo
                          ? "Draw the board slide for every scene — free and instant, no AI images"
                          : "Generate missing visuals with AI — respects each scene's visual type",
                      })}
                      {arrow}
                      {stepBtn({
                        n: 3,
                        label: "🎬 Generate Video",
                        done: null,
                        complete: false,
                        accent: ready,
                        onClick: tryGenerateVideo,
                        title: ready
                          ? "Render the final video"
                          : "Needs a voice and a visual on every scene first",
                      })}
                    </div>
                  </div>
                  {renderBlock && !ready && (
                    <div className="mt-2 flex items-start justify-between gap-2 rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-xs font-semibold text-amber-900">
                      <span>⚠ {renderBlock}</span>
                      <button
                        onClick={() => setRenderBlock(null)}
                        className="shrink-0 text-amber-700 hover:text-amber-900"
                        title="Dismiss"
                      >
                        ✕
                      </button>
                    </div>
                  )}
                  {bulkMsg && (
                    <p className="mt-2 text-xs font-semibold text-indigo-700">{bulkMsg}</p>
                  )}
                </div>

                <div className="divide-y divide-gray-100">
                  {/* Lesson board style — one line */}
                  {isBoardLesson && (
                    <section className="flex flex-wrap items-center gap-2 px-3 py-2">
                      <h4
                        className="w-28 shrink-0 text-base font-extrabold text-slate-800"
                        title="Whiteboard: handwriting fonts + a marker pen writes each point while the voice speaks. Chalkboard: clean fonts, points appear instantly."
                      >
                        📐 Board
                      </h4>
                      {((data.lesson_format === "facts" ? ["pictures", "colour", "whiteboard", "board"] : ["colour", "whiteboard", "board"]) as ("pictures" | "colour" | "whiteboard" | "board")[]).map((th) => (
                        <button
                          key={th}
                          onClick={async () => {
                            if ((data.lesson_theme || "whiteboard") === th) return;
                            const res = await fetch(`${API}/videos/${videoId}`, {
                              method: "PATCH",
                              headers: { "Content-Type": "application/json" },
                              body: JSON.stringify({ lesson_theme: th }),
                            });
                            if (!res.ok) {
                              setError(`Style change failed (${res.status})`);
                              return;
                            }
                            setBulkMsg("Board style changed — click ② 📐 Generate slides to redraw (free, instant).");
                            await load();
                          }}
                          className={`rounded-lg border px-3 py-1.5 text-sm font-bold transition ${
                            (data.lesson_theme || "whiteboard") === th
                              ? "border-emerald-500 bg-emerald-50 text-emerald-800"
                              : "border-gray-300 bg-white text-slate-600 hover:border-emerald-300"
                          }`}
                        >
                          {th === "pictures" ? "🖼 Full-screen pictures" : th === "colour" ? "🌈 Colourful" : th === "whiteboard" ? "✍️ Whiteboard · handwriting" : "🟩 Chalkboard"}
                        </button>
                      ))}
                    </section>
                  )}
                  {/* Lesson visual aids — animations / pictures beside the board */}
                  {isBoardLesson && (() => {
                    const vis = Object.values(data.lesson_visuals || {});
                    const nAnim = vis.filter((v) => v.kind === "anim").length;
                    const nPic = vis.filter((v) => v.kind === "picture").length;
                    const nWait = vis.filter((v) => v.kind === "picture" && !v.ready).length;
                    return (
                      <section className="flex flex-wrap items-center gap-2 px-3 py-2">
                        <h4
                          className="w-28 shrink-0 text-base font-extrabold text-slate-800"
                          title="Claude picks these while writing the lesson. They play in a panel beside the board while that point is spoken."
                        >
                          🎬 Visuals
                        </h4>
                        {vis.length === 0 ? (
                          <span className="text-base text-slate-500">
                            None in this lesson — new lessons get animations and pictures automatically.
                          </span>
                        ) : (
                          <>
                            <span className="rounded-md bg-sky-100 px-2 py-0.5 text-base font-bold text-sky-800">🎬 {nAnim} animation{nAnim === 1 ? "" : "s"}</span>
                            <span className="rounded-md bg-amber-100 px-2 py-0.5 text-base font-bold text-amber-800">🖼 {nPic} picture{nPic === 1 ? "" : "s"}</span>
                            {nWait > 0 && (
                              <span className="text-sm text-slate-500">({nWait} picture{nWait === 1 ? "" : "s"} drawn when you click 📐 Generate slides — free)</span>
                            )}
                            <span className="text-sm text-slate-500">Marked 🎬 / 🖼 on the scene cards below.</span>
                          </>
                        )}
                      </section>
                    );
                  })()}
                  {/* Lesson maths check (SymPy) + review of flagged steps */}
                  {isBoardLesson && (
                    <MathCheckPanel
                      api={API}
                      videoId={videoId}
                      check={data.lesson_check}
                      reload={load}
                      setError={(m) => setError(m)}
                      setMsg={(m) => setBulkMsg(m)}
                    />
                  )}
                  {/* Lesson PDF study notes — one line */}
                  {isBoardLesson && (
                    <section className="flex flex-wrap items-center gap-2 px-3 py-2">
                      <h4
                        className="w-28 shrink-0 text-base font-extrabold text-slate-800"
                        title="A printable A4 handout built from this lesson: points with explanations, every worked example step by step, common mistakes, practice with solutions and a summary — branded with the channel name. Always matches the current lesson (fixes included)."
                      >
                        📄 Notes
                      </h4>
                      {data.lesson_language === "en-IN" ? (
                        <>
                          <a
                            href={`${API}/videos/${videoId}/lesson/notes.pdf`}
                            className="rounded-lg border border-emerald-500 bg-emerald-50 px-3 py-1.5 text-sm font-bold text-emerald-800 hover:bg-emerald-100"
                            download
                          >
                            ⬇ Download PDF notes
                          </a>
                          {data.lesson_notes?.public_ready ? (
                            <button
                              disabled={notesLinkBusy}
                              onClick={async () => {
                                setNotesLinkBusy(true);
                                try {
                                  const res = await fetch(`${API}/videos/${videoId}/lesson/notes/link`, { method: "POST" });
                                  const body = await res.json().catch(() => ({}));
                                  if (!res.ok) {
                                    setError(String(body.detail || `Notes link failed (${res.status})`));
                                    return;
                                  }
                                  try {
                                    await navigator.clipboard.writeText(body.url);
                                    setBulkMsg(`Public notes link copied: ${body.url}`);
                                  } catch {
                                    setBulkMsg(`Public notes link: ${body.url}`);
                                  }
                                  await load();
                                } finally {
                                  setNotesLinkBusy(false);
                                }
                              }}
                              className="rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-sm font-bold text-slate-600 hover:border-emerald-300 disabled:opacity-60"
                              title="Upload the latest notes to public hosting and copy a link to share (YouTube, WhatsApp, Telegram). The link never changes; clicking again refreshes the PDF."
                            >
                              {notesLinkBusy ? "Uploading…" : data.lesson_notes.url ? "🔗 Refresh & copy public link" : "🔗 Get public link"}
                            </button>
                          ) : (
                            <span className="text-sm text-slate-500" title="Needs a separate public R2 bucket — see README">
                              Free · English · public link needs notes hosting set up
                            </span>
                          )}
                        </>
                      ) : (
                        <span className="text-sm text-slate-500">
                          PDF notes are available for English lessons — create the next lesson in English.
                        </span>
                      )}
                    </section>
                  )}
                  {/* Lesson paid question bank */}
                  {isBoardLesson && (
                    <QuestionBankRow
                      api={API}
                      videoId={videoId}
                      qbank={data.lesson_qbank}
                      jobs={data.jobs}
                      english={data.lesson_language === "en-IN"}
                      reload={load}
                      setError={(m) => setError(m)}
                      setMsg={(m) => setBulkMsg(m)}
                    />
                  )}
                  {/* Lesson animated teacher — one line */}
                  {isBoardLesson && (
                    <section className="flex flex-wrap items-center gap-2 px-3 py-2">
                      <h4
                        className="w-28 shrink-0 text-base font-extrabold text-slate-800"
                        title="A cartoon teacher stands in the bottom-right corner and talks along with the voice (lip-sync + blinks). Slides leave room for them."
                      >
                        🧑‍🏫 Teacher
                      </h4>
                      {(
                        [
                          ["female", "👩‍🏫 Madam"],
                          ["male", "👨‍🏫 Sir"],
                          ["none", "None"],
                        ] as const
                      ).map(([tv, label]) => (
                        <button
                          key={tv}
                          onClick={async () => {
                            if ((data.lesson_teacher || "none") === tv) return;
                            // Madam speaks with a female voice, Sir with a male one.
                            const switchVoice =
                              !voiceFitsTeacher(data.lesson_voice, tv) &&
                              tv !== "none" &&
                              (!data.scenes.some((sc) => sc.audio_url) ||
                                confirm(
                                  `Switch to a ${tv === "female" ? "female" : "male"} voice too? Every scene's audio will be cleared and needs 🎙 Generate Voice again. (Cancel = keep the current voice.)`
                                ));
                            const res = await fetch(`${API}/videos/${videoId}`, {
                              method: "PATCH",
                              headers: { "Content-Type": "application/json" },
                              body: JSON.stringify(
                                switchVoice
                                  ? { lesson_teacher: tv, lesson_voice: { ...DEFAULT_TEACHER_VOICE[tv]!, ...(data.lesson_voice?.pace ? { pace: data.lesson_voice.pace } : {}) } }
                                  : { lesson_teacher: tv }
                              ),
                            });
                            if (!res.ok) {
                              setError(`Teacher change failed (${res.status})`);
                              return;
                            }
                            setBulkMsg(
                              switchVoice
                                ? "Teacher and voice changed — click 🎙 Generate Voice to re-voice every scene, then ② 📐 Generate slides and render."
                                : "Teacher changed — click ② 📐 Generate slides to redraw (free, instant), then render."
                            );
                            await load();
                          }}
                          className={`rounded-lg border px-3 py-1.5 text-sm font-bold transition ${
                            (data.lesson_teacher || "none") === tv
                              ? "border-emerald-500 bg-emerald-50 text-emerald-800"
                              : "border-gray-300 bg-white text-slate-600 hover:border-emerald-300"
                          }`}
                        >
                          {label}
                        </button>
                      ))}
                      <span className="mx-1 h-6 w-px bg-gray-200" />
                      <select
                        className="w-56 rounded-lg border border-gray-300 bg-white px-2.5 py-1.5 text-sm shadow-sm focus:border-emerald-400 focus:outline-none"
                        value={voiceKey(data.lesson_voice)}
                        title="The teacher's voice for every scene. Changing it clears the old audio — then click 🎙 Generate Voice."
                        onChange={async (e) => {
                          const picked = parseVoiceKey(e.target.value);
                          const next = picked && data.lesson_voice?.pace ? { ...picked, pace: data.lesson_voice.pace } : picked;
                          if (
                            data.scenes.some((sc) => sc.audio_url) &&
                            !confirm("Change the teacher voice? Every scene's audio will be cleared and needs 🎙 Generate Voice again.")
                          )
                            return;
                          const res = await fetch(`${API}/videos/${videoId}`, {
                            method: "PATCH",
                            headers: { "Content-Type": "application/json" },
                            body: JSON.stringify({ lesson_voice: next }),
                          });
                          if (!res.ok) {
                            setError(`Voice change failed (${res.status})`);
                            return;
                          }
                          setBulkMsg("Teacher voice changed — click 🎙 Generate Voice to voice every scene.");
                          await load();
                        }}
                      >
                        <option value="">Voice · channel default</option>
                        {teacherVoiceGroups((data.lesson_teacher || "none") as TeacherKind).map((g) => (
                          <optgroup key={g.model} label={g.label}>
                            {g.voices.map((v) => (
                              <option key={v.id} value={`${g.model}|${v.id}`}>
                                {v.gender === "Female" ? "♀" : "♂"} {v.label}
                                {v.recommended ? " ★" : ""}
                              </option>
                            ))}
                          </optgroup>
                        ))}
                        {data.lesson_voice &&
                          !voiceFitsTeacher(data.lesson_voice, (data.lesson_teacher || "none") as TeacherKind) && (
                            <option value={voiceKey(data.lesson_voice)}>{data.lesson_voice.id} (current)</option>
                          )}
                      </select>
                      {data.lesson_voice && (
                        <select
                          className="w-28 rounded-lg border border-gray-300 bg-white px-2 py-1.5 text-sm shadow-sm focus:border-emerald-400 focus:outline-none"
                          value={data.lesson_voice.pace ?? 1}
                          title="Teacher speaking speed for every scene. Changing it clears the old audio — then click 🎙 Generate Voice."
                          onChange={async (e) => {
                            if (
                              data.scenes.some((sc) => sc.audio_url) &&
                              !confirm("Change the speaking speed? Every scene's audio will be cleared and needs 🎙 Generate Voice again.")
                            )
                              return;
                            const res = await fetch(`${API}/videos/${videoId}`, {
                              method: "PATCH",
                              headers: { "Content-Type": "application/json" },
                              body: JSON.stringify({ lesson_voice: { ...data.lesson_voice, pace: Number(e.target.value) } }),
                            });
                            if (!res.ok) {
                              setError(`Speed change failed (${res.status})`);
                              return;
                            }
                            setBulkMsg("Speaking speed changed — click 🎙 Generate Voice to voice every scene.");
                            await load();
                          }}
                        >
                          {LESSON_PACES.map((p) => (
                            <option key={p} value={p}>
                              {paceLabel(p)}
                            </option>
                          ))}
                        </select>
                      )}
                      {data.lesson_voice && (
                        <button
                          onClick={() =>
                            playVoiceSample("teacher", {
                              tts_model: data.lesson_voice!.model,
                              voice_id: data.lesson_voice!.id,
                              tts_pace: data.lesson_voice!.pace ?? 1.0,
                              language: data.lesson_language || undefined,
                              text:
                                data.lesson_language === "en-IN"
                                  ? "Hello students! Today we will learn this chapter step by step. Watch the board carefully."
                                  : undefined,
                            })
                          }
                          disabled={bulkPreviewing && previewOwner === "teacher"}
                          className="rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-sm font-bold text-slate-600 hover:border-emerald-300 disabled:opacity-60"
                          title="Hear the teacher's voice"
                        >
                          {previewOwner === "teacher" ? (bulkPreviewing ? "Generating…" : "⏹ Stop") : "🔊 Preview"}
                        </button>
                      )}
                    </section>
                  )}
                  {/* Lesson step pauses — one line */}
                  {isLessonVideo && (
                    <section className="flex flex-wrap items-center gap-2 px-3 py-2">
                      <h4
                        className="w-28 shrink-0 text-base font-extrabold text-slate-800"
                        title="Silence after each step so students can read and copy: ~0.5 s after a line of text, ~0.9 s after a maths step, longer after a final answer and ~2.5 s on 'pause and try' practice questions. Applied when the video is generated (no re-voicing needed)."
                      >
                        ⏸ Pauses
                      </h4>
                      {(
                        [
                          ["off", "Off"],
                          ["short", "Short"],
                          ["normal", "Normal"],
                          ["long", "Long"],
                        ] as const
                      ).map(([pv, label]) => (
                        <button
                          key={pv}
                          onClick={async () => {
                            if ((data.lesson_pause || "normal") === pv) return;
                            const res = await fetch(`${API}/videos/${videoId}`, {
                              method: "PATCH",
                              headers: { "Content-Type": "application/json" },
                              body: JSON.stringify({ lesson_pause: pv }),
                            });
                            if (!res.ok) {
                              setError(`Pause change failed (${res.status})`);
                              return;
                            }
                            setBulkMsg("Pauses changed — click 🎬 Generate Video to apply (voice and slides stay as they are).");
                            await load();
                          }}
                          className={`rounded-lg border px-3 py-1.5 text-sm font-bold transition ${
                            (data.lesson_pause || "normal") === pv
                              ? "border-emerald-500 bg-emerald-50 text-emerald-800"
                              : "border-gray-300 bg-white text-slate-600 hover:border-emerald-300"
                          }`}
                        >
                          {label}
                        </button>
                      ))}
                    </section>
                  )}
                  {/* Voice — one line */}
                  <section className="flex flex-wrap items-center gap-2 px-3 py-2">
                    <h4
                      className="w-28 shrink-0 text-base font-extrabold text-slate-800"
                      title="Optional — left on channel default, every scene uses the channel's voice. Multiple speakers? Apply here, then change single scenes below."
                    >
                      🎙️ Voice
                    </h4>
                    <select
                      className={`${rowSelect} w-48`}
                      value={bulkVoiceModel}
                      onChange={(e) => {
                        setBulkVoiceModel(e.target.value);
                        setBulkVoice("");
                      }}
                      title="Voice model"
                    >
                      <option value="">Model · channel default</option>
                      <option value="bulbul:v3">Bulbul v3</option>
                      <option value="bulbul:v4-flash">Bulbul v4 Flash</option>
                      {data.el_voices && (
                        <option value={data.el_voices.model}>ElevenLabs · series cast</option>
                      )}
                    </select>
                    <select
                      className={`${rowSelect} w-52`}
                      value={bulkVoice}
                      onChange={(e) => setBulkVoice(e.target.value)}
                      disabled={!bulkVoiceModel}
                      title={bulkVoiceModel ? "Speaker for every scene" : "Pick a model first"}
                    >
                      <option value="">
                        {bulkVoiceModel ? "Choose a speaker…" : "Speaker · channel default"}
                      </option>
                      {bulkVoiceModel &&
                        voiceList(bulkVoiceModel).map((v) => (
                          <option key={v.id} value={v.id}>
                            {v.gender === "Female" ? "♀" : "♂"} {v.label}
                            {v.recommended ? " ★" : ""}
                          </option>
                        ))}
                    </select>
                    <select
                      className={`${rowSelect} w-48`}
                      value={bulkPace}
                      onChange={(e) => setBulkPace(e.target.value)}
                      title="Speaking pace"
                    >
                      <option value="">Pace · channel default</option>
                      {PACE_PRESETS.map((p) => (
                        <option key={p.value} value={p.value}>
                          {p.label}
                        </option>
                      ))}
                    </select>
                    <button
                      onClick={testBulkVoice}
                      disabled={bulkPreviewing && previewOwner === "bulk"}
                      title="Hear a short sample of the selected model / speaker / pace"
                      className={rowBtn}
                    >
                      {previewOwner === "bulk"
                        ? bulkPreviewing
                          ? "Generating…"
                          : "⏹ Stop"
                        : "🔊 Preview"}
                    </button>
                    <button
                      onClick={applyVoicesToAll}
                      className={rowBtn}
                      title="Save these voice settings on every scene (then click 🎙 Generate Voice)"
                    >
                      Apply to all scenes
                    </button>
                  </section>

                  {/* Visuals — one line (not for lessons: they use free board slides) */}
                  {!isLessonVideo && (
                    <section className="flex flex-wrap items-center gap-2 px-3 py-2">
                      <h4 className="w-28 shrink-0 text-base font-extrabold text-slate-800">🖼️ Visuals</h4>
                      <select
                        className={`${rowSelect} w-48`}
                        value={bulkKind}
                        onChange={(e) => setBulkKind(e.target.value)}
                        title="Visual type"
                      >
                        <option value="image">🖼 Image</option>
                        <option value="gif">🎞 GIF (AI)</option>
                        <option value="video">🎬 Video clip (AI)</option>
                      </select>
                      <button onClick={applyKindToAll} className={rowBtn}>
                        Set type for all
                      </button>
                      <span className="mx-1 h-6 w-px bg-gray-200" />
                      <button
                        onClick={fetchAllVisuals}
                        title="Fill missing visuals with free stock photos"
                        className={rowBtn}
                      >
                        📸 Fetch stock photos
                      </button>
                      <button
                        onClick={splitAllBeats}
                        disabled={splittingAll}
                        title={`Free: auto-split every scene into ~${segSeconds}s visual beats and save the prompts, so you can review them before generating. If beats are already saved, you'll be asked before overwriting them.`}
                        className={rowBtn}
                      >
                        {splittingAll ? "Splitting…" : "▦ Split into beats"}
                      </button>
                      {estBulkImages > 0 && (
                        <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 text-xs font-semibold text-indigo-700">
                          ≈ {estBulkImages} images · one every ~{segSeconds}s
                        </span>
                      )}
                    </section>
                  )}
                </div>

                {/* Footer: structure */}
                <div className="flex flex-wrap items-center justify-between gap-2 border-t border-gray-100 bg-slate-50/60 px-3 py-1.5">
                  <span className="text-xs text-gray-500">
                    Drag an image or clip onto any scene card to use your own visual.
                  </span>
                  <button onClick={() => addSceneAfter(undefined)} className={secondaryBtn}>
                    ➕ Add scene at end
                  </button>
                </div>
              </div>
            );
          })()}
          {data.scenes.length === 0 ? (
            <div className="rounded-xl border bg-white p-6 text-center text-gray-500">
              <p>No scenes yet.</p>
              <p className="mt-1">
                {busy
                  ? "The script job is running — this page refreshes automatically."
                  : "Scenes appear here once the script is generated."}
              </p>
            </div>
          ) : (
            data.scenes.map((scene) => {
              const d = draftOf(scene);
              return (
                <div
                  key={scene.id}
                  className="rounded-xl border border-gray-100 bg-white p-3 shadow-sm transition hover:shadow-md"
                  onDragOver={(e) => e.preventDefault()}
                  onDrop={(e) => {
                    e.preventDefault();
                    const f = e.dataTransfer.files?.[0];
                    if (f) uploadVisual(scene, f);
                  }}
                >
                  <div className="mb-2 flex flex-wrap items-center gap-1.5 text-sm">
                    <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-indigo-500 to-violet-500 text-sm font-extrabold text-white shadow-sm">
                      {scene.order}
                    </span>
                    <span className="text-base font-extrabold text-slate-900">Scene {scene.order}</span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-xs font-bold ${
                        scene.audio_url ? "bg-green-100 text-green-700" : "bg-gray-100 text-gray-500"
                      }`}
                      title={scene.audio_url ? "Voice ready" : "No voice yet"}
                    >
                      🎧 {scene.audio_url ? "✓" : "—"}
                    </span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-xs font-bold ${
                        scene.visual_url ? "bg-green-100 text-green-700" : "bg-gray-100 text-gray-500"
                      }`}
                      title={scene.visual_url ? "Visual ready" : "No visual yet"}
                    >
                      🖼 {scene.visual_url ? "✓" : "—"}
                    </span>
                    {scene.audio_duration ? (
                      <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-500">
                        ⏱ {scene.audio_duration.toFixed(1)}s
                      </span>
                    ) : null}
                    <span className="ml-auto flex flex-wrap items-center gap-1.5">
                      {!scene.slide && (
                      <select
                        className="rounded-md border border-gray-300 bg-white px-1.5 py-1 text-sm"
                        value={d.motion}
                        onChange={(e) => setDraft(scene, { motion: e.target.value })}
                        title="Camera motion for this scene (saved with 💾 Save)"
                      >
                        {MOTION_OPTIONS.map((m) => (
                          <option key={m} value={m}>
                            {m === "" ? "Motion: auto" : m}
                          </option>
                        ))}
                      </select>
                      )}
                      <SaveButton
                        onSave={() => saveScene(scene)}
                        className="rounded-md bg-slate-900 px-2.5 py-1 font-bold text-white hover:bg-slate-700"
                        title="Save narration, visual prompt and motion"
                      >
                        💾 Save
                      </SaveButton>
                      <button
                        onClick={() => addSceneAfter(scene.id)}
                        className="rounded-md border border-gray-300 bg-white px-2 py-1 font-semibold text-slate-700 hover:bg-gray-50"
                        title="Add a blank scene below — write narration, then voice + visual"
                      >
                        ➕
                      </button>
                      <button
                        onClick={() => removeScene(scene)}
                        className="rounded-md border border-red-200 bg-white px-2 py-1 font-semibold text-red-600 hover:bg-red-50"
                        title="Remove this scene"
                      >
                        🗑
                      </button>
                    </span>
                  </div>
                  <div className="grid gap-3 lg:grid-cols-2">
                  <div className="min-w-0">
                  {/* 1 · Narration + voice */}
                  <label className="block text-xs font-bold uppercase tracking-wide text-slate-400">
                    🎙 Narration
                  </label>
                  <textarea
                    className="mt-1 w-full resize-y rounded-lg border border-gray-300 bg-slate-50/60 px-2.5 py-1.5 text-[17px] leading-relaxed [field-sizing:content] focus:border-indigo-400 focus:outline-none focus:ring-2 focus:ring-indigo-200"
                    rows={Math.max(
                      2,
                      Math.min(16, Math.ceil(d.narration.length / 60) + (d.narration.match(/\n/g) || []).length)
                    )}
                    value={d.narration}
                    onChange={(e) => setDraft(scene, { narration: e.target.value })}
                  />
                  <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-sm">
                    {scene.audio_url ? (
                      <audio
                        controls
                        src={absUrl(scene.audio_url)}
                        className="h-7 w-full min-w-0 max-w-xs"
                      />
                    ) : (
                      <span className="rounded-full bg-gray-100 px-2.5 py-1 font-semibold text-gray-500">
                        ○ No voice yet
                      </span>
                    )}
                    <button
                      onClick={() => revoiceScene(scene.id)}
                      className="shrink-0 rounded-lg border border-gray-300 bg-white px-2 py-1 font-semibold text-slate-700 hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700"
                    >
                      🎙 {scene.audio_url ? "Re-voice" : "Generate voice"}
                    </button>
                    <select
                      value={sceneVoicePick[scene.id] ?? savedSceneVoice(scene)}
                      onChange={(e) => {
                        const val = e.target.value;
                        setSceneVoicePick((p) => {
                          const next = { ...p };
                          if (val === savedSceneVoice(scene)) delete next[scene.id];
                          else next[scene.id] = val;
                          return next;
                        });
                      }}
                      className={`min-w-0 max-w-56 rounded-lg border bg-white px-2 py-1 text-sm ${
                        scene.id in sceneVoicePick ? "border-amber-400 ring-2 ring-amber-100" : "border-gray-300"
                      }`}
                      title="Voice for this scene only (multi-speaker) — 🔊 to try it, ✓ Use to save"
                    >
                      <option value="">Channel voice</option>
                      {[...(data.el_voices ? [data.el_voices.model] : []), "bulbul:v3", "bulbul:v4-flash"].map((model) => (
                        <optgroup
                          key={model}
                          label={
                            model === "bulbul:v3"
                              ? "Bulbul v3"
                              : model === "bulbul:v4-flash"
                                ? "Bulbul v4 Flash"
                                : "ElevenLabs · series cast"
                          }
                        >
                          {voiceList(model).map((v) => (
                            <option key={`${model}|${v.id}`} value={`${model}|${v.id}`}>
                              {v.gender === "Female" ? "♀" : "♂"} {v.label}
                              {v.recommended ? " ★" : ""}
                            </option>
                          ))}
                        </optgroup>
                      ))}
                    </select>
                    <button
                      onClick={() =>
                        previewSceneVoice(
                          scene,
                          sceneVoicePick[scene.id] ?? savedSceneVoice(scene),
                          d.narration
                        )
                      }
                      disabled={bulkPreviewing && previewOwner === `scene-${scene.id}`}
                      title="Hear this scene's narration in the selected voice (not saved)"
                      className="shrink-0 rounded-lg border border-gray-300 bg-white px-2 py-1 font-semibold text-slate-700 hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700 disabled:opacity-50"
                    >
                      {previewOwner === `scene-${scene.id}`
                        ? bulkPreviewing
                          ? "Generating…"
                          : "⏹ Stop"
                        : "🔊 Preview"}
                    </button>
                    {scene.id in sceneVoicePick && (
                      <>
                        <button
                          onClick={async () => {
                            await setSceneVoice(scene, sceneVoicePick[scene.id]);
                            setSceneVoicePick((p) => {
                              const next = { ...p };
                              delete next[scene.id];
                              return next;
                            });
                          }}
                          title="Save this voice for the scene — then Re-voice to apply it"
                          className="shrink-0 rounded-lg bg-emerald-600 px-2 py-1 font-bold text-white hover:bg-emerald-700"
                        >
                          ✓ Use voice
                        </button>
                        <button
                          onClick={() =>
                            setSceneVoicePick((p) => {
                              const next = { ...p };
                              delete next[scene.id];
                              return next;
                            })
                          }
                          title="Discard — keep the current voice"
                          className="shrink-0 px-1 font-semibold text-gray-400 hover:text-gray-700"
                        >
                          ✕
                        </button>
                      </>
                    )}
                  </div>

                  </div>
                  {/* Right column · Visual prompt, then visuals */}
                  <div className="min-w-0 border-t border-gray-100 pt-2 lg:border-l lg:border-t-0 lg:pl-3 lg:pt-0">
                    {scene.slide ? (
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-xs font-bold uppercase tracking-wide text-emerald-700">📐 Board slide</span>
                        {(() => {
                          const vis = data.lesson_visuals?.[slideKey(scene.slide)];
                          if (!vis) return null;
                          return (
                            <span
                              className={`inline-flex max-w-full items-center gap-1.5 rounded-md px-1.5 py-0.5 text-sm font-bold ${
                                vis.kind === "anim" ? "bg-sky-100 text-sky-800" : "bg-amber-100 text-amber-800"
                              }`}
                              title={vis.kind === "anim"
                                ? `Animation plays beside the board while this line is spoken: ${vis.label}`
                                : `Cartoon picture beside the board: ${vis.label}${vis.ready ? "" : " (drawn when slides are generated)"}`}
                            >
                              {vis.kind === "picture" && vis.url && (
                                // eslint-disable-next-line @next/next/no-img-element
                                <img src={absUrl(vis.url)} alt="" className="h-6 w-8 rounded object-cover" />
                              )}
                              <span className="truncate">
                                {vis.kind === "anim" ? "🎬" : "🖼"} {vis.label}
                                {vis.kind === "picture" && !vis.ready ? " · pending" : ""}
                              </span>
                            </span>
                          );
                        })()}
                        {mathIssueKeys.has(slideKey(scene.slide)) && (
                          <span
                            className="rounded-md bg-rose-100 px-1.5 py-0.5 text-xs font-extrabold text-rose-700"
                            title="The maths check flagged the new line on this board — see 🧮 Maths in Scene tools"
                          >
                            ⚠ check maths
                          </span>
                        )}
                        <span className="min-w-0 flex-1 truncate text-base text-slate-600" title={scene.visual_prompt || ""}>
                          {scene.visual_prompt}
                        </span>
                        <button
                          onClick={() => generateSceneVisual(scene.id)}
                          className="rounded-lg border border-emerald-300 bg-emerald-50 px-2 py-1 text-sm font-bold text-emerald-800 hover:bg-emerald-100"
                          title="Draw this scene's board slide again (free)"
                        >
                          ↻ {scene.visual_url ? "Re-render slide" : "Render slide"}
                        </button>
                      </div>
                    ) : (
                    <>
                    <div className="flex items-center justify-between gap-2">
                      <label className="text-xs font-bold uppercase tracking-wide text-slate-400">
                        🎨 Visual prompt (English)
                      </label>
                      <button
                        onClick={() => copyPrompt(scene.id, d.visual_prompt)}
                        className="rounded-md px-2 py-0.5 text-sm font-semibold text-slate-500 hover:bg-gray-100"
                      >
                        {copiedId === scene.id ? "Copied ✓" : "📋 Copy"}
                      </button>
                    </div>
                    <textarea
                      className="mt-1 w-full resize-y rounded-lg border border-gray-300 px-2 py-1 text-base leading-relaxed [field-sizing:content] focus:border-indigo-400 focus:outline-none focus:ring-2 focus:ring-indigo-200"
                      rows={Math.max(2, Math.min(8, Math.ceil(d.visual_prompt.length / 90)))}
                      value={d.visual_prompt}
                      onChange={(e) => setDraft(scene, { visual_prompt: e.target.value })}
                    />
                    <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-sm">
                      <select
                        value={d.visual_kind}
                        onChange={(e) => setKind(scene, e.target.value)}
                        className="rounded-lg border border-gray-300 bg-white px-2 py-1 text-sm"
                        title="Visual type for this scene only"
                      >
                        <option value="image">🖼 Image</option>
                        <option value="gif">🎞 GIF</option>
                        <option value="video">🎬 Video</option>
                      </select>
                      <button
                        onClick={() => generateSceneVisual(scene.id)}
                        className="rounded-lg bg-gradient-to-r from-indigo-500 to-violet-500 px-2 py-1 font-bold text-white shadow-sm hover:opacity-90"
                        title="Generate with AI — image/GIF ~₹0.25 (fal) or free-quota (gemini), video clip ~₹25-45 (fal)"
                      >
                        ✨ Generate AI
                      </button>
                      <button
                        onClick={() => fetchSceneVisual(scene.id)}
                        className="rounded-lg border border-gray-300 bg-white px-2 py-1 font-semibold text-slate-700 hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700"
                      >
                        📸 Fetch photo
                      </button>
                      <label className="cursor-pointer rounded-lg border border-gray-300 bg-white px-2 py-1 font-semibold text-slate-700 hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700">
                        ⬆ {scene.visual_url ? "Replace" : "Upload"}
                        <input
                          type="file"
                          accept="image/*,video/*"
                          className="hidden"
                          onChange={(e) => {
                            const f = e.target.files?.[0];
                            if (f) uploadVisual(scene, f);
                            e.target.value = "";
                          }}
                        />
                      </label>
                      {scene.visual_url && (
                        <a
                          href={absUrl(scene.visual_url)}
                          download
                          target="_blank"
                          rel="noreferrer"
                          className="rounded-lg border border-gray-300 bg-white px-2 py-1 font-semibold text-slate-700 hover:bg-gray-50"
                          title="Download this visual"
                        >
                          ⬇
                        </a>
                      )}
                      {uploadingId === scene.id && <span className="text-gray-400">Uploading…</span>}
                    </div>
                    </>
                    )}

                    {scene.visual_url && (
                      <div className="mt-2 flex flex-wrap items-start gap-2">
                        <div className="group relative w-44 shrink-0">
                          {scene.visual_type === "video" ? (
                            <video
                              controls
                              muted
                              src={absUrl(scene.visual_url)}
                              className="aspect-video w-full rounded-lg bg-black object-cover shadow-sm"
                            />
                          ) : (
                            // eslint-disable-next-line @next/next/no-img-element
                            <img
                              src={absUrl(scene.visual_url)}
                              alt={`Scene ${scene.order} visual`}
                              onClick={() =>
                                setLightbox({ src: absUrl(scene.visual_url!) || "", kind: "image", caption: `Scene ${scene.order}` })
                              }
                              className="aspect-video w-full cursor-zoom-in rounded-lg object-cover shadow-sm"
                            />
                          )}
                          <button
                            type="button"
                            onClick={() =>
                              setLightbox({
                                src: absUrl(scene.visual_url!) || "",
                                kind: scene.visual_type === "video" ? "video" : "image",
                                caption: `Scene ${scene.order}`,
                              })
                            }
                            title="View large"
                            className="absolute right-1 top-1 rounded-md bg-black/60 px-1.5 py-0.5 text-xs font-bold text-white opacity-80 shadow transition hover:bg-black/80 group-hover:opacity-100"
                          >
                            🔍
                          </button>
                        </div>
                        {subCount(scene) > 1 && (
                          <div className="min-w-0 flex-1">
                            <p className="mb-1 text-xs font-semibold text-indigo-800" title="Click a beat to zoom">
                              ▦ {subCount(scene)} beats · ~{segSeconds}s each
                            </p>
                            <div className="flex flex-wrap gap-1.5">
                              {parseSubs(scene).map((sub, i) => {
                                const subs = parseSubs(scene);
                                const wOf = (x: (typeof subs)[number]) =>
                                  x.words || (x.narration ? x.narration.trim().split(/\s+/).length : 0);
                                const totalW = subs.reduce((a, x) => a + wOf(x), 0) || 1;
                                const durEst =
                                  scene.audio_duration ||
                                  (scene.narration ? scene.narration.trim().split(/\s+/).length / 2.17 : 0);
                                const before = subs.slice(0, i).reduce((a, x) => a + wOf(x), 0);
                                const t0 = (durEst * before) / totalW;
                                const t1 = t0 + (durEst * wOf(sub)) / totalW;
                                const caption =
                                  `Beat ${i + 1} of ${subs.length} · ${fmtRange(t0, t1, i === subs.length - 1)}` +
                                  (sub.prompt ? `\n${sub.prompt}` : "");
                                const ring = i === 0 ? "ring-2 ring-indigo-500" : "ring-1 ring-gray-300";
                                return (
                                  <button
                                    key={i}
                                    onClick={() =>
                                      setLightbox({
                                        src: absUrl(sub.url) || "",
                                        kind: sub.type === "video" ? "video" : "image",
                                        caption,
                                      })
                                    }
                                    className="text-left"
                                    title={caption}
                                  >
                                    {sub.type === "video" ? (
                                      <video
                                        muted
                                        preload="metadata"
                                        src={absUrl(sub.url)}
                                        className={`aspect-video w-20 rounded-md object-cover ${ring}`}
                                      />
                                    ) : (
                                      // eslint-disable-next-line @next/next/no-img-element
                                      <img
                                        src={absUrl(sub.url)}
                                        alt=""
                                        className={`aspect-video w-20 rounded-md object-cover ${ring}`}
                                      />
                                    )}
                                    <span className="mt-0.5 block text-xs font-semibold text-gray-500">
                                      {i + 1} · {fmtT(t0)}
                                    </span>
                                  </button>
                                );
                              })}
                            </div>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                  </div>
                  {!scene.slide && estSceneVisuals(scene) > 1 && (
                    <div className="mt-2">
                      {!beatsOpen[scene.id] ? (
                        <button
                          onClick={() => openBeats(scene)}
                          className="rounded-md border border-indigo-200 bg-indigo-50 px-2.5 py-1 text-sm font-semibold text-indigo-700 hover:bg-indigo-100"
                        >
                          {parseSavedBeats(scene)
                            ? `▦ ${parseSavedBeats(scene)!.length} saved visual beats — view / edit`
                            : `▦ Split into visual beats (~${segSeconds}s each, ${estSceneVisuals(scene)} images)`}
                        </button>
                      ) : (
                        <div className="space-y-2 rounded-lg border border-indigo-100 bg-indigo-50/50 p-2">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <p
                              className="mr-auto text-sm font-bold text-indigo-900"
                              title="One image/GIF per beat — uncheck a beat to skip it. Generate AI / Fetch photo on this scene use these beats (the final prompt also gets the title anchor + channel style). If you edit the main visual prompt, press ↺ Auto-split to refresh."
                            >
                              ▦ Visual beats · {(beatsDrafts[scene.id] || []).filter((x) => x.enabled).length}/
                              {(beatsDrafts[scene.id] || []).length} on
                            </p>
                            <SaveButton
                              onSave={() => saveBeats(scene)}
                              className="rounded-md bg-slate-900 px-2.5 py-1 text-sm font-bold text-white hover:bg-slate-700"
                            >
                              💾 Save beats
                            </SaveButton>
                            <button
                              onClick={() =>
                                setBeatsDrafts((prev) => ({
                                  ...prev,
                                  [scene.id]: planBeatsFE(scene),
                                }))
                              }
                              title="Re-split from the scene's current visual prompt"
                              className="rounded-md border border-gray-300 bg-white px-2 py-1 text-sm font-semibold hover:bg-gray-50"
                            >
                              ↺ Auto-split
                            </button>
                            <button
                              onClick={() => setBeatsOpen((prev) => ({ ...prev, [scene.id]: false }))}
                              className="rounded-md border border-gray-300 bg-white px-2 py-1 text-sm font-semibold hover:bg-gray-50"
                            >
                              Hide
                            </button>
                          </div>
                          <div className="grid gap-1.5 lg:grid-cols-2">
                            {(beatsDrafts[scene.id] || []).map((b, bi) => {
                              const beats = beatsDrafts[scene.id] || [];
                              const wOf = (x: VisualBeat) =>
                                x.words ||
                                (x.narration ? x.narration.trim().split(/\s+/).length : 0);
                              const totalW = beats.reduce((a, x) => a + wOf(x), 0) || 1;
                              const durEst =
                                scene.audio_duration ||
                                (scene.narration
                                  ? scene.narration.trim().split(/\s+/).length / 2.17
                                  : 0);
                              const before = beats
                                .slice(0, bi)
                                .reduce((a, x) => a + wOf(x), 0);
                              const t0 = (durEst * before) / totalW;
                              const t1 = t0 + (durEst * wOf(b)) / totalW;
                              return (
                                <div
                                  key={bi}
                                  className={`rounded-md border bg-white p-1.5 ${b.enabled ? "" : "opacity-50"}`}
                                >
                                  <div className="flex items-center gap-1.5 text-xs font-semibold text-gray-600">
                                    <label className="flex shrink-0 items-center gap-1">
                                      <input
                                        type="checkbox"
                                        checked={b.enabled}
                                        onChange={(e) =>
                                          setBeatsDrafts((prev) => ({
                                            ...prev,
                                            [scene.id]: (prev[scene.id] || []).map((x, xi) =>
                                              xi === bi ? { ...x, enabled: e.target.checked } : x
                                            ),
                                          }))
                                        }
                                        className="h-3.5 w-3.5"
                                      />
                                      Beat {bi + 1}
                                    </label>
                                    <span className="shrink-0 text-gray-400">
                                      {fmtRange(t0, t1, bi === beats.length - 1)}
                                    </span>
                                    {b.shot && <span className="truncate text-gray-400">· {b.shot}</span>}
                                  </div>
                                  <textarea
                                    className="mt-1 w-full rounded border border-gray-300 px-1.5 py-1 text-sm leading-snug"
                                    rows={2}
                                    value={b.prompt}
                                    onChange={(e) =>
                                      setBeatsDrafts((prev) => ({
                                        ...prev,
                                        [scene.id]: (prev[scene.id] || []).map((x, xi) =>
                                          xi === bi ? { ...x, prompt: e.target.value } : x
                                        ),
                                      }))
                                    }
                                  />
                                  {b.narration && (
                                    <p className="truncate text-base italic text-gray-500" title={b.narration}>
                                      “{b.narration}”
                                    </p>
                                  )}
                                </div>
                              );
                            })}
                          </div>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              );
            })
          )}
        </div>
      )}

      {renderModalOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
          onClick={() => setRenderModalOpen(false)}
        >
          <div
            className="max-h-[90vh] w-full max-w-md space-y-2.5 overflow-y-auto rounded-2xl bg-white p-4 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div>
              <h2 className="text-base font-extrabold text-slate-900">🎬 Generate Video</h2>
              <p className="text-xs text-gray-500">Defaults come from your channel — untick anything to skip it this time.</p>
            </div>

            <div
              className="rounded-lg border border-indigo-100 bg-indigo-50/70 px-3 py-2 text-xs font-semibold text-indigo-900"
              title="Manage ads in the Output tab → Advertisement playlist (Save · Add to video · Remove). Each slot shows for its duration, then the next; the list loops until the video ends."
            >
              📢 Ads:{" "}
              {savedAdItems.length
                ? `${savedAdItems.length} slot(s) saved — added to the video`
                : "none on this video (set them in the Output tab)"}
            </div>

            <div className="rounded-lg border border-gray-200 px-3 py-2">
              <label
                className="flex cursor-pointer items-center gap-2 text-sm font-bold text-slate-800"
                title={`Vertical 9:16 clips (1080×1920), snapped to scene cuts, each ≤60s, from the clean master. Possible: up to ${possibleShots} · recommended ${recShots}.`}
              >
                <input
                  type="checkbox"
                  checked={socialShots}
                  onChange={(e) => setSocialShots(e.target.checked)}
                  className="h-4 w-4"
                />
                📱 Social shots (Shorts / Reels)
              </label>
              {socialShots && (
                <div className="mt-1.5 flex flex-wrap items-center gap-2 pl-6 text-xs">
                  <span className="text-gray-500">Shots</span>
                  <input
                    type="number"
                    min={1}
                    max={possibleShots || 1}
                    step={1}
                    placeholder={String(recShots)}
                    value={shotsCount}
                    onChange={(e) => setShotsCount(e.target.value)}
                    className="w-16 rounded-md border border-gray-300 px-1.5 py-1 text-xs"
                    title={`Blank = recommended ${recShots} (max ${possibleShots})`}
                  />
                  <label className="flex cursor-pointer items-center gap-1 text-slate-700">
                    <input
                      type="checkbox"
                      checked={burnLabel}
                      onChange={(e) => setBurnLabel(e.target.checked)}
                      className="h-3.5 w-3.5"
                    />
                    Part number on each
                  </label>
                  {Number(shotsCount || recShots) < minShots60 && (
                    <span className="w-full text-amber-600">
                      Min {minShots60} keeps every part ≤60s — adjusted up if needed.
                    </span>
                  )}
                </div>
              )}
            </div>

            <div className="rounded-lg border border-gray-200 px-3 py-2">
              <label
                className="flex cursor-pointer items-center gap-2 text-sm font-bold text-slate-800"
                title="A subtitles .srt (exact script text) is always created and uploaded to YouTube as switchable captions. Burn in only if you want them always visible on the 16:9 video — Shorts/Parts are centre-cropped, so burned lines get clipped there."
              >
                <input
                  type="checkbox"
                  checked={burnSubs}
                  onChange={(e) => setBurnSubs(e.target.checked)}
                  className="h-4 w-4"
                />
                💬 Burn subtitles into the video
              </label>
            </div>

            <div className="rounded-lg border border-gray-200 px-3 py-2">
              <label className="flex cursor-pointer items-center gap-2 text-sm font-bold text-slate-800">
                <input
                  type="checkbox"
                  checked={musicEnabled}
                  onChange={(e) => setMusicEnabled(e.target.checked)}
                  className="h-4 w-4"
                />
                🎵 Background music
              </label>
              {musicEnabled &&
                (data.video.music_url || channelMusicUrl ? (
                  <div className="mt-1.5 flex flex-wrap items-center gap-2 pl-6">
                    <audio
                      controls
                      src={absUrl(data.video.music_url || channelMusicUrl)}
                      className="h-7 min-w-0 flex-1"
                    />
                    <input
                      type="range"
                      min={0}
                      max={100}
                      value={musicVolPct ?? 22}
                      onChange={(e) => setMusicVolPct(Number(e.target.value))}
                      className="w-24"
                      title="Music volume"
                    />
                    <span className="w-9 text-right text-xs font-semibold">{musicVolPct ?? 22}%</span>
                  </div>
                ) : (
                  <p className="mt-1 pl-6 text-xs text-amber-600">
                    No track set — pick one in the Output tab music section first.
                  </p>
                ))}
            </div>

            <div className="flex flex-wrap items-center justify-end gap-2 pt-1">
              <span className="mr-auto text-[11px] font-semibold text-gray-500">
                {savedAdItems.length ? `📢 ${savedAdItems.length} ad(s)` : "📢 no ads"}
                {" · "}
                {musicEnabled && (data.video.music_url || channelMusicUrl)
                  ? `🎵 ${musicVolPct ?? 22}%`
                  : "🎵 off"}
                {burnSubs ? " · 💬 subs" : ""}
                {socialShots ? " · 📱 shots" : ""}
              </span>
              <button
                onClick={() => setRenderModalOpen(false)}
                className="rounded-lg border px-3 py-1.5 text-sm font-semibold hover:bg-gray-50"
              >
                Cancel
              </button>
              <button
                onClick={confirmRender}
                className="rounded-lg bg-gradient-to-r from-indigo-500 to-violet-500 px-4 py-1.5 text-sm font-bold text-white shadow-md shadow-indigo-500/25 transition hover:opacity-90"
              >
                🎬 Generate
              </button>
            </div>
          </div>
        </div>
      )}

      {lightbox && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/90 p-4"
          onClick={() => setLightbox(null)}
        >
          <div className="absolute right-4 top-4 flex gap-2">
            <a
              href={lightbox.src}
              target="_blank"
              rel="noreferrer"
              onClick={(e) => e.stopPropagation()}
              className="rounded-md bg-white/90 px-3 py-1 text-sm font-semibold hover:bg-white"
            >
              Open original ↗
            </a>
            <button
              className="rounded-md bg-white px-3 py-1 text-sm font-semibold"
              onClick={() => setLightbox(null)}
            >
              ✕ Close (Esc)
            </button>
          </div>
          <div
            className="flex max-h-[92vh] flex-col items-center"
            onClick={(e) => e.stopPropagation()}
          >
            {lightbox.kind === "video" ? (
              <video
                controls
                autoPlay
                src={lightbox.src}
                className="max-h-[82vh] w-auto max-w-full rounded"
              />
            ) : (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={lightbox.src}
                alt=""
                className="max-h-[82vh] w-auto max-w-full rounded"
              />
            )}
            {lightbox.caption && (
              <p className="mt-3 max-w-3xl whitespace-pre-line text-center text-sm text-white/90">
                {lightbox.caption}
              </p>
            )}
          </div>
        </div>
      )}

      {data.jobs.length > 0 && (
        <div className="mt-3 overflow-hidden rounded-xl border border-gray-100 bg-white shadow-sm">
          <div className="flex items-center justify-between border-b border-gray-100 bg-slate-50 px-3 py-1.5">
            <h2 className="text-xs font-extrabold uppercase tracking-wide text-slate-500">⚙️ Recent jobs</h2>
            <span className="text-[11px] text-gray-400">last {data.jobs.length}</span>
          </div>
          {data.jobs.map((j) => {
            const active = j.status === "queued" || j.status === "running";
            const chip =
              j.status === "done"
                ? "bg-green-100 text-green-700"
                : j.status === "failed"
                  ? "bg-red-100 text-red-700"
                  : j.status === "running"
                    ? "bg-indigo-100 text-indigo-700"
                    : j.status === "queued"
                      ? "bg-amber-100 text-amber-800"
                      : "bg-gray-100 text-gray-600";
            return (
              <div
                key={j.id}
                className="flex items-center gap-2 border-b border-gray-50 px-3 py-1.5 text-xs last:border-b-0"
              >
                <span className={`w-16 shrink-0 rounded-full px-1.5 py-0.5 text-center text-[10px] font-bold uppercase ${chip}`}>
                  {j.status}
                </span>
                <span className="shrink-0 font-semibold text-slate-700">
                  {JOB_TYPE_LABELS[j.type] || j.type}
                </span>
                <span className="shrink-0 text-gray-400">
                  #{j.id}
                  {j.attempts > 1 ? ` · try ${j.attempts}` : ""}
                </span>
                {j.status === "running" && j.progress != null && (
                  <span className="flex shrink-0 items-center gap-1.5">
                    <span className="h-1.5 w-28 overflow-hidden rounded-full bg-gray-200">
                      <span
                        className="block h-full bg-indigo-500 transition-all"
                        style={{ width: `${j.progress}%` }}
                      />
                    </span>
                    <b className="text-indigo-700">{j.progress}%</b>
                  </span>
                )}
                {j.error && (
                  <span className="min-w-0 flex-1 truncate text-red-600" title={j.error}>
                    {j.error}
                  </span>
                )}
                {active && (
                  <button
                    onClick={() => stopJob(j.id)}
                    className="ml-auto shrink-0 rounded-md border border-red-300 px-2 py-0.5 text-[11px] font-semibold text-red-600 hover:bg-red-50"
                  >
                    Stop
                  </button>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
