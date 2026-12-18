"use client";

import { useState } from "react";

export type OverlayItem = {
  kind: "image" | "scroll" | "text";
  text: string;
  image_url: string;
  position: string;
  style: string; // "banner" | "scorebug" (image/text kinds)
  seconds: number;
};

const SECOND_OPTIONS = [30, 60, 90, 120, 180, 300];

export function parseOverlayItems(raw?: string | null): OverlayItem[] {
  if (!raw) return [];
  try {
    const data = JSON.parse(raw);
    if (!Array.isArray(data)) return [];
    return data
      .filter((it) => it && ["image", "scroll", "text"].includes(it.kind))
      .map((it) => ({
        kind: it.kind,
        text: it.text || "",
        image_url: it.image_url || "",
        position: it.position || "bottom-right",
        style: it.style === "scorebug" ? "scorebug" : "banner",
        seconds: Math.max(30, Math.round((Number(it.seconds) || 30) / 30) * 30),
      }));
  } catch {
    return [];
  }
}

export function legacyToItems(owner?: {
  overlay_type?: string | null;
  overlay_text?: string | null;
  overlay_image_url?: string | null;
  overlay_position?: string | null;
  overlay_playlist?: string | null;
} | null): OverlayItem[] {
  if (!owner) return [];
  const parsed = parseOverlayItems(owner.overlay_playlist);
  if (parsed.length) return parsed;
  if (owner.overlay_type === "scroll" && owner.overlay_text) {
    return [{
      kind: "scroll", text: owner.overlay_text, image_url: "",
      position: owner.overlay_position || "bottom-right", style: "banner", seconds: 30,
    }];
  }
  if (owner.overlay_type === "static" && owner.overlay_image_url) {
    return [{
      kind: "image", text: "", image_url: owner.overlay_image_url,
      position: owner.overlay_position || "bottom-right", style: "banner", seconds: 30,
    }];
  }
  return [];
}

export default function OverlayPlaylistEditor({
  items,
  onChange,
  onUploadImage,
}: {
  items: OverlayItem[];
  onChange: (items: OverlayItem[]) => void;
  onUploadImage: (file: File) => Promise<string>;
}) {
  const [uploadingIdx, setUploadingIdx] = useState<number | null>(null);

  const update = (i: number, patch: Partial<OverlayItem>) =>
    onChange(items.map((it, j) => (j === i ? { ...it, ...patch } : it)));

  const remove = (i: number) => onChange(items.filter((_, j) => j !== i));

  const move = (i: number, dir: -1 | 1) => {
    const j = i + dir;
    if (j < 0 || j >= items.length) return;
    const next = [...items];
    [next[i], next[j]] = [next[j], next[i]];
    onChange(next);
  };

  const total = items.reduce((a, it) => a + (it.seconds || 30), 0);

  return (
    <div className="space-y-2">
      {items.length === 0 && (
        <p className="rounded-lg border border-dashed border-gray-300 bg-white/60 px-2.5 py-1.5 text-[11px] text-gray-400">
          No ads yet — ads rotate in order, each for its duration, then loop.
        </p>
      )}
      {items.map((it, i) => (
        <div key={i} className="space-y-1.5 rounded-lg border border-gray-200 bg-white p-2">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-bold text-gray-400">AD {i + 1}</span>
            <select
              className="rounded-md border border-gray-300 px-1.5 py-1 text-xs"
              value={it.kind}
              onChange={(e) => update(i, { kind: e.target.value as OverlayItem["kind"] })}
            >
              <option value="image">🖼 Static image</option>
              <option value="scroll">📢 Scrolling text</option>
              <option value="text">🔤 Static text</option>
            </select>
            <select
              className="rounded-md border border-gray-300 px-1.5 py-1 text-xs"
              value={it.seconds}
              onChange={(e) => update(i, { seconds: Number(e.target.value) })}
              title="How long this ad shows before the next one"
            >
              {SECOND_OPTIONS.map((s) => (
                <option key={s} value={s}>
                  {s}s
                </option>
              ))}
            </select>
            <span className="ml-auto flex gap-1">
              <button onClick={() => move(i, -1)} disabled={i === 0} className="rounded border px-2 py-0.5 text-xs hover:bg-gray-50 disabled:opacity-40" title="Move up">↑</button>
              <button onClick={() => move(i, 1)} disabled={i === items.length - 1} className="rounded border px-2 py-0.5 text-xs hover:bg-gray-50 disabled:opacity-40" title="Move down">↓</button>
              <button onClick={() => remove(i)} className="rounded border border-red-300 px-2 py-0.5 text-xs text-red-600 hover:bg-red-50" title="Remove ad">🗑</button>
            </span>
          </div>

          {it.kind === "image" && (
            <div className="flex flex-wrap items-center gap-2">
              {it.image_url && (
                // eslint-disable-next-line @next/next/no-img-element
                <img src={it.image_url.startsWith("http") ? it.image_url : it.image_url} alt="" className="h-10 rounded border object-contain" />
              )}
              <label className="cursor-pointer rounded-md border px-2.5 py-1 text-xs hover:bg-gray-100">
                {uploadingIdx === i ? "Uploading…" : it.image_url ? "Replace image" : "Upload image"}
                <input
                  type="file"
                  accept="image/*"
                  className="hidden"
                  onChange={async (e) => {
                    const f = e.target.files?.[0];
                    e.target.value = "";
                    if (!f) return;
                    setUploadingIdx(i);
                    try {
                      const url = await onUploadImage(f);
                      update(i, { image_url: url });
                    } finally {
                      setUploadingIdx(null);
                    }
                  }}
                />
              </label>
              <select
                className="rounded-md border border-gray-300 px-1.5 py-1 text-xs"
                value={it.style}
                onChange={(e) =>
                  update(i, {
                    style: e.target.value,
                    position: e.target.value === "scorebug" ? "top-left" : "bottom-right",
                  })
                }
                title="Banner (large) or score bug (compact corner)"
              >
                <option value="banner">Banner</option>
                <option value="scorebug">🏏 Score bug</option>
              </select>
              <select
                className="rounded-md border border-gray-300 px-1.5 py-1 text-xs"
                value={it.position}
                onChange={(e) => update(i, { position: e.target.value })}
              >
                <option value="bottom-right">Bottom right</option>
                <option value="bottom-left">Bottom left</option>
                <option value="top-right">Top right</option>
                <option value="top-left">Top left</option>
              </select>
            </div>
          )}

          {(it.kind === "scroll" || it.kind === "text") && (
            <div className="flex flex-wrap items-center gap-2">
              <input
                className="min-w-40 flex-1 rounded-md border border-gray-300 px-2 py-1 text-[15px]"
                placeholder={
                  it.kind === "scroll"
                    ? "Scrolling line — e.g. Subscribe for daily videos • New video every day at 7 PM"
                    : "Static promo line shown on screen"
                }
                value={it.text}
                onChange={(e) => update(i, { text: e.target.value })}
              />
              <select
                className="rounded-md border border-gray-300 px-1.5 py-1 text-xs"
                value={it.style}
                onChange={(e) =>
                  update(i, {
                    style: e.target.value,
                    position: e.target.value === "scorebug" ? "top-left" : "bottom",
                  })
                }
                title="Banner (big bottom/top line) or score bug (compact corner box)"
              >
                <option value="banner">Banner</option>
                <option value="scorebug">🏏 Score bug</option>
              </select>
              {it.style === "scorebug" ? (
                <select
                  className="rounded-md border border-gray-300 px-1.5 py-1 text-xs"
                  value={it.position}
                  onChange={(e) => update(i, { position: e.target.value })}
                >
                  <option value="top-left">Top left</option>
                  <option value="top-right">Top right</option>
                  <option value="bottom-left">Bottom left</option>
                  <option value="bottom-right">Bottom right</option>
                </select>
              ) : (
                <select
                  className="rounded-md border border-gray-300 px-1.5 py-1 text-xs"
                  value={it.position?.startsWith("top") ? "top" : "bottom"}
                  onChange={(e) => update(i, { position: e.target.value })}
                  title="Where the text appears (bottom sits above the player controls)"
                >
                  <option value="bottom">⬇ Bottom</option>
                  <option value="top">⬆ Top</option>
                </select>
              )}
            </div>
          )}
        </div>
      ))}

      <div className="flex flex-wrap items-center gap-2">
        <button
          onClick={() =>
            onChange([
              ...items,
              { kind: "scroll", text: "", image_url: "", position: "bottom-right", style: "banner", seconds: 30 },
            ])
          }
          className="rounded-lg border border-indigo-200 bg-indigo-50 px-2.5 py-1 text-xs font-bold text-indigo-700 hover:bg-indigo-100"
        >
          ➕ Add ad slot
        </button>
        {items.length > 0 && (
          <span className="text-xs text-gray-400">
            Full rotation = {total}s, then repeats until video ends.
          </span>
        )}
      </div>
    </div>
  );
}
