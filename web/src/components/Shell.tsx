"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const NAV = [
  { href: "/dashboard", label: "Dashboard", icon: "🏠" },
  { href: "/channels", label: "Channels", icon: "📺" },
  { href: "/videos", label: "Videos", icon: "🎬" },
  { href: "/shots", label: "Shot Splitter", icon: "✂️" },
];

export default function Shell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const isLogin = pathname === "/login";

  if (isLogin) {
    return <>{children}</>;
  }

  const isActive = (href: string) =>
    pathname === href || pathname.startsWith(href + "/");

  return (
    <div className="min-h-screen">
      {/* Desktop sidebar */}
      <aside className="fixed inset-y-0 left-0 z-40 hidden w-64 flex-col border-r border-white/10 bg-gradient-to-b from-[#0a0f22] via-[#101733] to-[#1b1440] text-white shadow-2xl md:flex">
        <div className="flex items-center gap-3 px-5 py-6">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 via-violet-500 to-fuchsia-500 text-xl shadow-lg shadow-violet-500/40">
            🎬
          </div>
          <div>
            <p className="text-base font-extrabold leading-tight tracking-tight">
              Faceless Studio
            </p>
            <p className="text-[11px] font-medium uppercase tracking-widest text-slate-400">
              Creator Suite
            </p>
          </div>
        </div>

        <nav className="flex-1 space-y-1 px-3">
          {NAV.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className={`flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-semibold transition ${
                isActive(item.href)
                  ? "bg-white/10 text-white shadow-inner"
                  : "text-slate-300 hover:bg-white/5 hover:text-white"
              }`}
            >
              <span>{item.icon}</span>
              {item.label}
              {isActive(item.href) && (
                <span className="ml-auto h-2 w-2 rounded-full bg-fuchsia-400" />
              )}
            </Link>
          ))}
          <Link
            href="/videos/new"
            className="mt-4 flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-indigo-500 to-violet-500 px-3 py-2.5 text-sm font-bold text-white shadow-lg shadow-indigo-500/30 transition hover:from-indigo-400 hover:to-violet-400"
          >
            ➕ New Video
          </Link>
        </nav>

        <div className="p-4">
          <div className="rounded-2xl bg-gradient-to-br from-violet-600 via-indigo-600 to-fuchsia-600 p-4 shadow-lg shadow-violet-900/40">
            <p className="text-sm font-extrabold">⭐ Go Pro</p>
            <p className="mt-1 text-xs leading-relaxed text-violet-100">
              4K renders · Premium AI voices · Priority queue · No watermark
            </p>
            <button
              disabled
              title="Subscriptions launch soon"
              className="mt-3 w-full cursor-not-allowed rounded-lg bg-white/90 py-1.5 text-xs font-bold text-violet-700 opacity-80"
            >
              Upgrade — coming soon
            </button>
          </div>
          <p className="mt-3 text-center text-[11px] text-slate-500">
            youtube.com/@FacelessStudio
          </p>
        </div>
      </aside>

      {/* Mobile top bar */}
      <header className="sticky top-0 z-40 bg-gradient-to-r from-[#0a0f22] to-[#1b1440] text-white md:hidden">
        <div className="flex items-center justify-between px-4 py-3">
          <div className="flex items-center gap-2">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-indigo-500 to-fuchsia-500">
              🎬
            </div>
            <span className="font-extrabold">Faceless Studio</span>
          </div>
          <Link
            href="/videos/new"
            className="rounded-lg bg-gradient-to-r from-indigo-500 to-violet-500 px-3 py-1.5 text-xs font-bold"
          >
            ➕ New
          </Link>
        </div>
        <nav className="flex gap-1 overflow-x-auto px-3 pb-3">
          {NAV.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className={`whitespace-nowrap rounded-lg px-3 py-1.5 text-sm font-semibold ${
                isActive(item.href)
                  ? "bg-white/15 text-white"
                  : "text-slate-300 hover:bg-white/5"
              }`}
            >
              {item.icon} {item.label}
            </Link>
          ))}
        </nav>
      </header>

      <div className="md:pl-64">{children}</div>
    </div>
  );
}
