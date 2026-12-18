import { createHash, timingSafeEqual } from "crypto";
import { NextRequest, NextResponse } from "next/server";
import { SESSION_COOKIE, SESSION_DAYS, authConfig, createSession } from "../../../lib/session";

export const dynamic = "force-dynamic";

// Brute-force brake: per IP, at most 8 failed attempts per 15 minutes.
const FAILS = new Map<string, { n: number; t: number }>();
const WINDOW_MS = 15 * 60 * 1000;
const MAX_FAILS = 8;

function sameSecret(a: string, b: string): boolean {
  // Hash first so lengths match; timingSafeEqual avoids leaking via timing.
  const ha = createHash("sha256").update(a).digest();
  const hb = createHash("sha256").update(b).digest();
  return timingSafeEqual(ha, hb);
}

function clientIp(req: NextRequest): string {
  return (req.headers.get("x-forwarded-for") || "").split(",")[0].trim() || "local";
}

/** Tells the login page whether login has been configured on the server. */
export async function GET() {
  return NextResponse.json({ configured: authConfig().ready });
}

export async function POST(req: NextRequest) {
  const cfg = authConfig();
  if (!cfg.ready) {
    return NextResponse.json(
      {
        error:
          "Login is not set up yet: add ADMIN_EMAIL, ADMIN_PASSWORD and SESSION_SECRET (16+ characters) to the web service in Railway.",
      },
      { status: 503 }
    );
  }
  const ip = clientIp(req);
  const now = Date.now();
  const f = FAILS.get(ip);
  if (f && now - f.t < WINDOW_MS && f.n >= MAX_FAILS) {
    return NextResponse.json({ error: "Too many attempts — try again in 15 minutes." }, { status: 429 });
  }

  let email = "";
  let password = "";
  try {
    const body = await req.json();
    email = String(body?.email || "").trim().toLowerCase();
    password = String(body?.password || "");
  } catch {
    return NextResponse.json({ error: "Invalid request" }, { status: 400 });
  }

  const ok = sameSecret(email, cfg.email) && sameSecret(password, cfg.password);
  if (!ok) {
    const cur = f && now - f.t < WINDOW_MS ? f : { n: 0, t: now };
    FAILS.set(ip, { n: cur.n + 1, t: cur.t });
    return NextResponse.json({ error: "Wrong email or password" }, { status: 401 });
  }
  FAILS.delete(ip);

  const res = NextResponse.json({ ok: true });
  res.cookies.set(SESSION_COOKIE, await createSession(cfg.email, cfg.secret), {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "lax",
    path: "/",
    maxAge: SESSION_DAYS * 86400,
  });
  return res;
}
