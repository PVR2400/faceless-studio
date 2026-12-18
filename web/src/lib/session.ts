// Signed session cookie (HMAC-SHA256, Web Crypto) shared by the login route,
// the page middleware and the /backend API proxy.
//
// Web service env (server-only, set in Railway):
//   ADMIN_EMAIL, ADMIN_PASSWORD  — the login
//   SESSION_SECRET               — 16+ random chars; changing it signs everyone out
//   API_SECRET                   — same value as on the api service (X-Api-Key)

export const SESSION_COOKIE = "fs_session";
export const SESSION_DAYS = 30;

const enc = new TextEncoder();

function b64url(bytes: Uint8Array): string {
  let s = "";
  for (const b of bytes) s += String.fromCharCode(b);
  return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function fromB64url(s: string): Uint8Array<ArrayBuffer> {
  const bin = atob(s.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((s.length + 3) % 4));
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

async function hmacKey(secret: string): Promise<CryptoKey> {
  return crypto.subtle.importKey("raw", enc.encode(secret), { name: "HMAC", hash: "SHA-256" }, false, [
    "sign",
    "verify",
  ]);
}

/** Login is usable only when all three values are present. */
export function authConfig() {
  const email = (process.env.ADMIN_EMAIL || "").trim().toLowerCase();
  const password = process.env.ADMIN_PASSWORD || "";
  const secret = process.env.SESSION_SECRET || "";
  return { email, password, secret, ready: Boolean(email && password && secret.length >= 16) };
}

export async function createSession(email: string, secret: string, days = SESSION_DAYS): Promise<string> {
  const payload = b64url(enc.encode(JSON.stringify({ e: email, x: Date.now() + days * 86400_000 })));
  const sig = new Uint8Array(await crypto.subtle.sign("HMAC", await hmacKey(secret), enc.encode(payload)));
  return `${payload}.${b64url(sig)}`;
}

/** The signed-in email, or null if the cookie is missing, forged or expired. */
export async function verifySession(token: string | undefined, secret: string): Promise<string | null> {
  if (!token || !secret) return null;
  const [payload, sig] = token.split(".");
  if (!payload || !sig) return null;
  try {
    const ok = await crypto.subtle.verify("HMAC", await hmacKey(secret), fromB64url(sig), enc.encode(payload));
    if (!ok) return null; // constant-time comparison inside verify()
    const data = JSON.parse(new TextDecoder().decode(fromB64url(payload)));
    if (typeof data?.e !== "string" || typeof data?.x !== "number" || data.x < Date.now()) return null;
    return data.e;
  } catch {
    return null;
  }
}
