"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const NAV = [
  { href: "/dashboard", label: "Dashboard", icon: "🏠" },
  { href: "/channels", label: "Channels", icon: "📺" },
  { href: "/videos", label: "Videos", icon: "🎬" },
  { href: "/series", label: "Web Series", icon: "🎭" },
  { href: "/shots", label: "Shot Splitter", icon: "✂️" },
  { href: "/publish", label: "Publish", icon: "🚀" },
];

export default function Shell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const isLogin = pathname === "/login";

  if (isLogin) {
    return <>{children}</>;
  }

  const signOut = async () => {
    await fetch("/api/logout", { method: "POST" }).catch(() => {});
    window.location.href = "/login";
  };

  const isActive = (href: string) =>
    pathname === href || pathname.startsWith(href + "/");

  return (
    <div className="min-h-screen">
      {/* Desktop sidebar */}
      <aside className="fixed inset-y-0 left-0 z-40 hidden w-52 flex-col border-r border-white/10 bg-gradient-to-b from-[#0a0f22] via-[#101733] to-[#1b1440] text-white shadow-2xl md:flex">
        <div className="flex items-center gap-2.5 px-4 py-4">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-indigo-500 via-violet-500 to-fuchsia-500 text-base shadow-lg shadow-violet-500/40">
            🎬
          </div>
          <div>
            <p className="text-sm font-extrabold leading-tight tracking-tight">
              Faceless Studio
            </p>
            <p className="text-[10px] font-medium uppercase tracking-widest text-slate-400">
              Creator Suite
            </p>
          </div>
        </div>

        <nav className="flex-1 space-y-0.5 px-2.5">
          {NAV.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className={`flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm font-semibold transition ${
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
        </nav>

        <div className="p-3">
          <div
            className="rounded-xl bg-gradient-to-br from-violet-600 via-indigo-600 to-fuchsia-600 px-3 py-2 shadow-lg shadow-violet-900/40"
            title="4K renders · Premium AI voices · Priority queue · No watermark — subscriptions launch soon"
          >
            <p className="text-xs font-extrabold">⭐ Go Pro <span className="font-normal text-violet-200">· coming soon</span></p>
          </div>
          <button
            onClick={signOut}
            className="mt-2 w-full rounded-lg px-2.5 py-1.5 text-left text-xs font-semibold text-slate-400 transition hover:bg-white/5 hover:text-white"
          >
            ⎋ Sign out
          </button>
          <p className="mt-1 text-center text-[10px] text-slate-500">
            youtube.com/@FacelessStudio
          </p>
        </div>
      </aside>

      {/* Mobile top bar */}
      <header className="sticky top-0 z-40 bg-gradient-to-r from-[#0a0f22] to-[#1b1440] text-white md:hidden">
        <div className="flex items-center justify-between px-3 py-2">
          <div className="flex items-center gap-2">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-indigo-500 to-fuchsia-500">
              🎬
            </div>
            <span className="font-extrabold">Faceless Studio</span>
          </div>
          <div className="flex items-center gap-1.5">
            <Link
              href="/videos/new"
              className="rounded-lg bg-gradient-to-r from-indigo-500 to-violet-500 px-3 py-1.5 text-xs font-bold"
            >
              ➕ New
            </Link>
            <button onClick={signOut} className="rounded-lg px-2 py-1.5 text-xs font-semibold text-slate-300" title="Sign out">
              ⎋
            </button>
          </div>
        </div>
        <nav className="flex gap-1 overflow-x-auto px-2.5 pb-2">
          {NAV.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className={`whitespace-nowrap rounded-lg px-2.5 py-1 text-xs font-semibold ${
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

      <div className="md:pl-52">{children}</div>
    </div>
  );
}
