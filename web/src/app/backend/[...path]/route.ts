import { NextRequest, NextResponse } from "next/server";
import { SESSION_COOKIE, verifySession } from "../../../lib/session";

// Same-origin proxy to the FastAPI service. The browser never talks to the
// API directly: this checks the login cookie, adds the shared X-Api-Key and
// streams both ways (large uploads, video Range requests for seeking).
export const dynamic = "force-dynamic";

const API_BASE = (process.env.API_INTERNAL_URL || process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(
  /\/+$/,
  ""
);

// Request headers that must not be forwarded (hop-by-hop, our cookie, and
// accept-encoding so the API answers uncompressed and lengths stay valid).
const DROP_REQ = [
  "host",
  "connection",
  "keep-alive",
  "transfer-encoding",
  "te",
  "trailer",
  "upgrade",
  "cookie",
  "accept-encoding",
  "content-length",
  "expect", // "100-continue" (big uploads) is rejected by Node's fetch
  "x-api-key",
];
const DROP_RES = ["connection", "keep-alive", "transfer-encoding", "set-cookie"];

async function proxy(req: NextRequest, ctx: { params: Promise<{ path: string[] }> }) {
  const email = await verifySession(req.cookies.get(SESSION_COOKIE)?.value, process.env.SESSION_SECRET || "");
  if (!email) return NextResponse.json({ detail: "Not signed in" }, { status: 401 });

  const { path } = await ctx.params;
  const url = `${API_BASE}/${path.map(encodeURIComponent).join("/")}${req.nextUrl.search}`;
  const headers = new Headers(req.headers);
  for (const h of DROP_REQ) headers.delete(h);
  if (process.env.API_SECRET) headers.set("x-api-key", process.env.API_SECRET);

  const init: RequestInit & { duplex?: "half" } = { method: req.method, headers, redirect: "manual" };
  if (req.method !== "GET" && req.method !== "HEAD") {
    init.body = req.body;
    init.duplex = "half"; // stream the upload instead of buffering it
  }

  let upstream: Response;
  try {
    upstream = await fetch(url, init);
  } catch {
    return NextResponse.json({ detail: "API is unreachable" }, { status: 502 });
  }
  const out = new Headers(upstream.headers);
  for (const h of DROP_RES) out.delete(h);
  if (out.has("content-encoding")) {
    // fetch() already decoded the body: its old length/encoding no longer apply.
    out.delete("content-encoding");
    out.delete("content-length");
  }
  return new Response(upstream.body, { status: upstream.status, statusText: upstream.statusText, headers: out });
}

export { proxy as GET, proxy as POST, proxy as PUT, proxy as PATCH, proxy as DELETE, proxy as HEAD, proxy as OPTIONS };
