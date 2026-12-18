"use client";

import type { ReactNode } from "react";

// ---------- Shared design kit (one look across the whole app) ----------

export function Card({
  className = "",
  children,
}: {
  className?: string;
  children: ReactNode;
}) {
  return (
    <div className={`rounded-2xl border border-gray-100 bg-white shadow-sm ${className}`}>
      {children}
    </div>
  );
}

export function PageHeader({
  icon,
  title,
  subtitle,
  actions,
}: {
  icon: string;
  title: string;
  subtitle?: string;
  actions?: ReactNode;
}) {
  return (
    <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
      <div className="flex min-w-0 items-center gap-2.5">
        <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-violet-500 text-base shadow-md shadow-indigo-500/25">
          {icon}
        </div>
        <div className="min-w-0">
          <h1 className="truncate text-xl font-extrabold tracking-tight text-slate-900">
            {title}
          </h1>
          {subtitle && <p className="truncate text-xs text-gray-500">{subtitle}</p>}
        </div>
      </div>
      {actions && <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export const STATUS_STYLES: Record<string, string> = {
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

export const STATUS_LABELS: Record<string, string> = {
  draft: "Draft",
  scripting: "Scripting…",
  scripted: "Script Ready",
  voicing: "Voicing…",
  voiced: "Voice Ready",
  visuals_ready: "Visual Ready",
  rendering: "Generating…",
  rendered: "Generated",
  failed: "Failed",
};

export function StatusPill({
  status,
  youtubeUrl,
}: {
  status: string;
  youtubeUrl?: string | null;
}) {
  // Published is the final status: show it alone (as a watch link) instead
  // of the pipeline status plus a second "Published" badge.
  if (youtubeUrl) {
    return (
      <a
        href={youtubeUrl}
        target="_blank"
        rel="noreferrer"
        onClick={(e) => e.stopPropagation()}
        className="inline-flex items-center gap-1 whitespace-nowrap rounded-full bg-red-50 px-2.5 py-1 text-xs font-bold text-red-600 ring-1 ring-red-100 hover:bg-red-100"
        title="Published on YouTube — click to watch"
      >
        ▶ Published
      </a>
    );
  }
  return (
    <span
      className={`whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-bold ${
        STATUS_STYLES[status] || "bg-gray-100 text-gray-700"
      }`}
    >
      {STATUS_LABELS[status] || status}
    </span>
  );
}

export function SegmentedTabs<T extends string>({
  options,
  value,
  onChange,
}: {
  options: Array<{ value: T; label: string; count?: number }>;
  value: T;
  onChange: (v: T) => void;
}) {
  return (
    <div className="inline-flex flex-wrap gap-1 rounded-full border border-gray-200 bg-slate-50 p-1">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          onClick={() => onChange(o.value)}
          className={`rounded-full px-3.5 py-1.5 text-sm font-bold transition ${
            value === o.value
              ? "bg-slate-900 text-white shadow-sm"
              : "text-slate-500 hover:bg-white hover:text-slate-800"
          }`}
        >
          {o.label}
          {o.count != null && (
            <span
              className={`ml-1.5 rounded-full px-1.5 py-0.5 text-[10px] font-extrabold ${
                value === o.value ? "bg-white/20 text-white" : "bg-gray-200/70 text-gray-500"
              }`}
            >
              {o.count}
            </span>
          )}
        </button>
      ))}
    </div>
  );
}

export function SearchInput({
  value,
  onChange,
  placeholder = "Search…",
  className = "",
}: {
  value: string;
  onChange: (v: string) => void;
  placeholder?: string;
  className?: string;
}) {
  return (
    <div className={`relative ${className}`}>
      <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-sm text-gray-400">
        🔍
      </span>
      <input
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        className="w-full rounded-xl border border-gray-300 bg-white py-2 pl-9 pr-8 text-sm shadow-sm focus:border-indigo-400 focus:outline-none focus:ring-2 focus:ring-indigo-200"
      />
      {value && (
        <button
          type="button"
          onClick={() => onChange("")}
          className="absolute right-2 top-1/2 -translate-y-1/2 rounded-full px-1 text-xs text-gray-400 hover:text-gray-600"
          title="Clear search"
        >
          ✕
        </button>
      )}
    </div>
  );
}

export function EmptyState({
  icon,
  title,
  desc,
  action,
}: {
  icon: string;
  title: string;
  desc?: string;
  action?: ReactNode;
}) {
  return (
    <div className="rounded-xl border border-dashed border-gray-300 bg-white/60 p-6 text-center">
      <p className="text-2xl">{icon}</p>
      <p className="mt-1.5 font-extrabold text-slate-800">{title}</p>
      {desc && <p className="mx-auto mt-1 max-w-md text-sm text-gray-500">{desc}</p>}
      {action && <div className="mt-3">{action}</div>}
    </div>
  );
}
