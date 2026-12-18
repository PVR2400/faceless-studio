import { NextRequest, NextResponse } from "next/server";
import { SESSION_COOKIE, verifySession } from "./lib/session";

// Every page needs a valid session; signed-out visitors go to /login.
// (/backend/* checks the session itself — it streams uploads, so it must not
// pass through middleware, which buffers request bodies.)
export async function middleware(req: NextRequest) {
  const email = await verifySession(req.cookies.get(SESSION_COOKIE)?.value, process.env.SESSION_SECRET || "");
  if (email) return NextResponse.next();
  const url = req.nextUrl.clone();
  url.pathname = "/login";
  url.search = "";
  const next = req.nextUrl.pathname + req.nextUrl.search;
  if (next && next !== "/") url.searchParams.set("next", next);
  return NextResponse.redirect(url);
}

export const config = {
  runtime: "nodejs",
  matcher: ["/((?!login|api/login|api/logout|backend/|_next/|favicon\\.ico|.*\\.(?:png|jpg|jpeg|svg|ico|webp|txt)$).*)"],
};
