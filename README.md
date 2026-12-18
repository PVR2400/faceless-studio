# Faceless Studio 🎬

Turn one topic into a finished faceless YouTube video:

**topic → Claude script → Sarvam voice → visuals (stock / AI / upload) → FFmpeg render → final.mp4 + Short**

Built for Telugu documentary/explainer content (English works too). Hosted on
**Railway** with **Cloudflare R2** storage — nothing runs on your laptop.

## Stack

| Layer | Choice |
|---|---|
| Backend | Python 3.12 · FastAPI · SQLAlchemy 2.0 (async) · Alembic · Pydantic v2 |
| Queue / workers | Redis + RQ (script / voice / visual / render jobs, 3 attempts each) |
| Database | Postgres 16 |
| Frontend | Next.js 15 (App Router) · TypeScript · Tailwind CSS 4 |
| Storage | Local files (dev) · Cloudflare R2 via S3-compatible API (prod) |
| Render | FFmpeg via `backend/app/render/assemble.py` (1080p, −14 LUFS, Short cut) |
| Script AI | Claude (direct Anthropic API or any Anthropic-compatible gateway) |
| Voice | Sarvam Bulbul v3 / v4-flash (37 voices + 200 personas, previewable) |
| Visuals | Stock (Pixabay/Pexels/Openverse), AI images/GIFs/video, manual upload |

## How it works

1. **Channel** — language, TTS voice (model + speaker + pace), style prompt, default music
2. **New video** — topic + target words → Claude returns title, description, tags,
   full narration and per-scene `{narration, visual_prompt, image_keywords, motion}`
3. **Voice** — Sarvam synthesizes each scene (sentence-split at 2,500 chars), saved as WAV
4. **Visuals** — per scene: fetch stock photo, generate AI image/GIF/video, or upload your own
5. **Render** — worker assembles scenes with FFmpeg (Ken Burns motion, music loop + ducking,
   loudness normalize) → `final.mp4` (16:9) + `short.mp4` (9:16)

Every step is re-runnable per scene: edit narration, copy prompts, re-voice one
scene, replace one visual, stop a running job — without redoing the rest.

## Repo layout

```
faceless-studio/
  docker-compose.yml        api + worker + web + postgres + redis (local dev)
  .env.example              every environment variable, documented
  SPEC.md                   original Phase 1 spec
  backend/
    Dockerfile              python:3.12-slim + ffmpeg + Noto fonts (Telugu)
    pyproject.toml
    alembic/                migrations (0001 schema … 0005 music)
    app/
      main.py  config.py  db.py  models.py  schemas.py
      storage.py            LocalStorage + R2Storage
      queue.py              RQ enqueue helpers (scene-scoped jobs)
      routers/              channels, videos, scenes, jobs, files
      services/             claude_client, sarvam_tts, stock, fal_ai, gemini, pollinations
      workers/              script_job, voice_job, visual_job, ai_visual_job, render_job
      render/assemble.py    FFmpeg assembler (callable + CLI)
    workers/worker.py       RQ worker entrypoint
    tests/                  pytest suite (see Testing)
  web/                      Next.js app (dashboard, channels, videos, editor)
```

## Local development (Docker Compose)

```bash
git clone https://github.com/PVR2400/faceless-studio.git
cd faceless-studio
cp .env.example .env        # fill in the keys you have; blanks are OK to start
docker compose up --build
```

- Web: http://localhost:3000 (login with any email/password — demo auth)
- API: http://localhost:8000/health

> RQ needs fork(), so workers run in containers (not natively on Windows).

## Production deployment (Railway + Cloudflare R2)

### 1. Cloudflare R2 (storage, free tier: 10 GB)
1. dash.cloudflare.com → **R2** → **Create bucket** → `faceless-studio`
2. **R2 → API Tokens → Create Account API Token** — permissions **Object Read & Write**
   on bucket `faceless-studio` only. Copy **Access Key ID** + **Secret Access Key**.
3. Endpoint is `https://<account-id>.r2.cloudflarestorage.com`
   (visible on the R2 overview / bucket page).
4. Bucket **Settings → CORS policy** (required for direct browser uploads):
   ```json
   [{"AllowedOrigins": ["https://<your-web-domain>"],
     "AllowedMethods": ["PUT", "GET", "HEAD"],
     "AllowedHeaders": ["*"], "ExposeHeaders": ["ETag"], "MaxAgeSeconds": 3600}]
   ```
5. **Public notes bucket** (optional — for lesson notes PDF links in YouTube descriptions):
   - **Create bucket** → `faceless-notes` (a SEPARATE bucket: never make `faceless-studio`
     public — its file paths are guessable).
   - `faceless-notes` → **Settings → Public access → R2.dev subdomain → Allow**. Copy the
     `https://pub-….r2.dev` URL (or connect a custom domain like `notes.yourdomain.com`).
   - **R2 → API Tokens** → edit the token from step 2 → add bucket `faceless-notes`
     (Object Read & Write).
   - Set `R2_PUBLIC_BUCKET_NAME=faceless-notes` and `PUBLIC_FILES_BASE_URL=<that URL>`
     on **api** and **worker**.

### 2. Railway project
1. railway.app → **New Project** → **Deploy from GitHub repo** → `faceless-studio`
2. Install the Railway GitHub App for the repo (github.com/apps/railway-app) if the
   repo picker shows "No repositories found".
3. **Add Postgres + Redis** (New → Database). You now have 5 services total:
   the repo service you created plus 4 more GitHub-repo services.
4. Configure each app service:

   | Service | Root Directory | Start command |
   |---|---|---|
   | `api` | `backend` | *(Dockerfile default: `alembic upgrade head && uvicorn … $PORT`)* |
   | `web` | `web` | *(Dockerfile default: `node server.js`)* |
   | `worker` | `backend` | `python -m workers.worker` |

   Migrations run automatically on api boot (`alembic upgrade head`).
5. **Variables** — see table below. On `api` + `worker` set DB/Redis/storage/keys;
   on `web` set `NEXT_PUBLIC_API_URL` (step 6). Saving variables redeploys.
6. **Domains**: api → Settings → Networking → Generate Domain → paste that URL into
   web's `NEXT_PUBLIC_API_URL`; then web → Generate Domain = your public app URL.

### Environment variables (complete list)

| Variable | Where | Purpose |
|---|---|---|
| `DATABASE_URL` | api, worker | Railway Postgres URL (used as-is; code adds `+psycopg`) |
| `REDIS_URL` | api, worker | Railway Redis URL |
| `STORAGE_BACKEND` | api, worker | `local` (dev) or `r2` (prod) |
| `LOCAL_STORAGE_DIR` | api, worker | Local storage root (dev) |
| `R2_ENDPOINT_URL` | api, worker | `https://<account>.r2.cloudflarestorage.com` |
| `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` | api, worker | Account API token keys |
| `R2_BUCKET_NAME` | api, worker | `faceless-studio` |
| `R2_PUBLIC_BUCKET_NAME` | api, worker | Optional public bucket for lesson notes PDFs, e.g. `faceless-notes` |
| `PUBLIC_FILES_BASE_URL` | api, worker | Its public URL, e.g. `https://pub-xxxx.r2.dev` |
| `ANTHROPIC_API_KEY` | api, worker | Claude API key (`sk-ant-…`) |
| `ANTHROPIC_BASE_URL` | api, worker | Optional gateway, e.g. `https://openrouter.ai/api/v1` (blank = direct) |
| `CLAUDE_MODEL` | api, worker | e.g. `claude-sonnet-5-5` (OpenRouter: `anthropic/claude-sonnet-4.5`) |
| `SARVAM_API_KEY` | api, worker | Sarvam subscription key |
| `SARVAM_MODEL` | api, worker | Default model when a channel doesn't specify (`bulbul:v3`) |
| `SARVAM_SAMPLE_RATE` | api, worker | Output Hz (default 48000) |
| `SARVAM_ENABLE_PREPROCESSING` | api, worker | Text normalization (default true) |
| `STOCK_PROVIDER` | worker | `pixabay` \| `pexels` \| `openverse` (no key) |
| `PIXABAY_API_KEY` / `PEXELS_API_KEY` | worker | Stock API keys (free) |
| `IMAGE_PROVIDER` | worker | `pollinations` (free, no key) \| `fal` \| `gemini` for image/GIF kinds |
| `FAL_API_KEY`, `FAL_IMAGE_MODEL`, `FAL_VIDEO_MODEL` | worker | fal.ai (image ~₹0.25, video clips pricier) |
| `GEMINI_API_KEY`, `GEMINI_IMAGE_MODEL` | worker | Google AI Studio key (image models need billing for quota) |
| `OPENAI_API_KEY`, `OPENAI_IMAGE_MODEL` | worker | OpenAI images (`IMAGE_PROVIDER=openai`); retired model names auto-map |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | api, worker | YouTube OAuth client (worker needs them to refresh tokens) |
| `GOOGLE_REDIRECT_URI` | api | `https://<api-domain>/publish/youtube/callback` — must match the OAuth client exactly |
| `WEB_BASE_URL` | api | Public web origin; the OAuth callback redirects back to `<web>/publish` |
| `SECRET_KEY` | api, worker | Encrypts stored YouTube tokens — **same value on both services** |
| `TOKEN_ENCRYPTION_KEY` | api, worker | Optional ready Fernet key; overrides `SECRET_KEY` |
| `NEXT_PUBLIC_API_URL` | web | API origin the web server's `/backend` proxy forwards to (baked in at build time; `API_INTERNAL_URL` overrides at runtime) |
| `API_INTERNAL_URL` | web | Optional runtime target for the proxy, e.g. Railway private URL `http://<api>.railway.internal:<port>` |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | web | The login. Required — without them nobody can sign in |
| `SESSION_SECRET` | web | 16+ random characters signing the login cookie (changing it signs everyone out) |
| `API_SECRET` | api, web | Same random value on both: the API rejects every request without it (except `/health` and the YouTube OAuth callback) |
| `PORT` | injected | Railway assigns; api/worker/image containers listen on it |

## Login protection

The browser never calls the API directly. Every request goes to the web app's
same-origin `/backend/*` route, which checks the signed login cookie and
forwards to FastAPI with `X-Api-Key: $API_SECRET`. FastAPI refuses requests
without the key (including `/docs`), so the API URL alone is useless to
anyone else. Pages without a valid session redirect to `/login`.

Generate secrets with e.g. `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
Leaving `API_SECRET` unset keeps the API open (local development only).

## YouTube publishing setup (one-time)

One Google Cloud OAuth client serves every channel; each channel connects with its own
Google sign-in on the **Publish** page.

1. console.cloud.google.com → create a project (e.g. `faceless-studio`).
2. **APIs & Services → Library** → enable **YouTube Data API v3**.
3. **OAuth consent screen** → User type **External** → app name, support email,
   developer email. Scopes: `youtube.upload`, `youtube.readonly` and `youtube.force-ssl`
   (needed to upload subtitles as captions; channels connected before it was added show a
   **Reconnect** prompt on the Publish page).
   Under **Test users**, add the Google account that owns each YouTube channel.
4. **Credentials → Create credentials → OAuth client ID** → type **Web application**.
   Authorized redirect URI: `https://<api-domain>/publish/youtube/callback`
   (local dev: `http://localhost:8000/publish/youtube/callback`).
5. Copy the Client ID + Client secret into Railway:
   - **api**: `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI`,
     `WEB_BASE_URL`, `SECRET_KEY`
   - **worker**: `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `SECRET_KEY` (same value as api)
6. In the app: **Publish → Connect YouTube** for each channel, approve the consent
   screen. ("Google hasn't verified this app" is expected in testing mode → Continue.)
7. Publish from a video's **Publish** tab (private by default).

Limits to know:
- **Testing mode**: refresh tokens expire after 7 days → reconnect the channel weekly
  until you submit the app for Google verification (needed for the `youtube.upload` scope
  in production, and to lift the 100-test-user cap).
- **Quota**: 10,000 units/day per project; one upload ≈ 1,600 units, thumbnail +50,
  captions +400 → about 4 full publishes/day with captions (6 without). Request more in the
  Cloud Console if needed.
- **Custom thumbnails** need a phone-verified YouTube channel; otherwise the upload still
  succeeds and the thumbnail step is skipped (logged on the job).
- Videos uploaded through unverified API projects may be locked to **private** by YouTube
  until the project passes an audit.

## Testing

```bash
cd backend
pip install -e .            # or use the project venv

# Unit tests (no DB/network; ffmpeg test auto-skips without ffmpeg)
pytest tests/ -q

# DB integration tests (local Postgres+Redis, migrated):
docker run -d --name fs-pg -e POSTGRES_USER=studio -e POSTGRES_PASSWORD=studio \
  -e POSTGRES_DB=studio -p 5433:5432 postgres:16
docker run -d --name fs-redis -p 6380:6379 redis:7-alpine
DATABASE_URL=postgresql+psycopg://studio:studio@localhost:5433/studio \
REDIS_URL=redis://localhost:6380/0 FS_RUN_DB_TESTS=1 \
  alembic upgrade head && FS_RUN_DB_TESTS=1 pytest tests/test_api_integration.py -q
```

## Usage flow

1. **Channels** → create (language, voice model + speaker with ▶ preview, pace
   preset, style prompt, optional default music upload)
2. **Videos → New video** → topic + target words → script generates (~1–3 min)
3. **Script tab** — edit title/description/tags/script · **Scenes tab** — edit
   narration/prompts, set Image/GIF/Video per scene (or bulk-apply on top)
4. **Generate voice** (all missing scenes) or per-scene **Re-voice**
5. **Visuals**: Fetch photo (stock) · Generate AI (image/GIF/video) · Upload/drag-drop
6. **Output tab** — music override + volume, **Generate Video**, then play/download
   `final.mp4` and `short.mp4`

## Troubleshooting

| Symptom | Fix |
|---|---|
| `/channels` 500 on fresh deploy | Migrations run on api boot; check api Deploy Logs for alembic output |
| Web calls `localhost:8000` | `NEXT_PUBLIC_API_URL` missing on **web** at build time — set it and redeploy |
| Browser upload fails (direct mode) | Add the R2 CORS policy (step 1.4) for your web origin |
| Claude: "credit balance too low" | Top up at console.anthropic.com → Billing (API credits are separate from Claude Pro) |
| Claude via gateway errors | Check `ANTHROPIC_BASE_URL` + provider-prefixed `CLAUDE_MODEL` on `worker` |
| Sarvam 400 "Speaker not recognized" | Speaker must belong to the selected model (v3 names ≠ v4 personas); pick from the dropdown |
| Gemini 429 quota | Free-tier image quota is 0/day — enable Google billing or use `IMAGE_PROVIDER=pollinations` |
| Pollinations 402 FREE_LIMIT | 1 image / 45 s per IP on free tier; pacing+backoff built in — Generate-all takes ~45 s/scene |
| fal "Exhausted balance / locked" | Top up at fal.ai/dashboard/billing; if locked, contact fal support (don't retry payments repeatedly) |
| Render 409 | A scene is missing voice or visual — the editor banner names the scene |
| Job stuck queued | Worker service down or `REDIS_URL` wrong on worker |
| Connect YouTube: "GOOGLE_CLIENT_ID is not configured" | Set the Google vars on **api** (see YouTube publishing setup) |
| Google `redirect_uri_mismatch` | `GOOGLE_REDIRECT_URI` on api must equal the OAuth client's redirect URI character-for-character |
| Google "access blocked / app not verified" | Add that Google account under OAuth consent screen → **Test users** |
| Publish fails with 401 / `invalid_grant` | Testing-mode token expired (7 days) or `SECRET_KEY` differs api vs worker → fix the key, then reconnect |

## Status

Phase 1 complete: scaffold/deploy → DB + CRUD → Claude script job → Sarvam voice
→ stock/AI visuals + uploads → FFmpeg render (final + Short) → background music,
voice picker with previews, job stop, bulk visual-kind, premium dashboard UI,
pytest suite.

Since then: auto-pipeline wizard, visual beats (new visual every ~5 s), social
shots (9:16 Part clips), generated thumbnails, ad/overlay playlists, quick music
remix, render resume, and **YouTube publishing** (OAuth connect per channel,
resumable upload with progress, custom thumbnail, stuck-upload reconciliation,
scheduled publish via `publishAt`, altered/synthetic-content disclosure on by default),
and **subtitles**: every render writes a script-aligned `subtitles.srt` (exact narration,
timed from the voice durations — no speech-to-text needed), optionally burned into the 16:9
video, and uploaded to YouTube as captions on publish.

Not built yet: vertical-friendly captions for Shorts/social Parts, Facebook/Instagram
publishing, batch mode and analytics.

## License

MIT
