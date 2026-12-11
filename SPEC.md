Faceless Studio: build spec (Phase 1 MVP)

Faceless Studio is a web app that turns one topic into a finished faceless YouTube video:
topic → script → scenes → voiceover → visuals → FFmpeg render → (later) YouTube upload.
The first channel is Telugu documentary/explainer content. English must also work.

## Principles
- `scenes` rows are the contract between steps. Every step reads them and writes back to them,
  so any single scene or step can be re-run without redoing the others.
- Slow work never runs in a request. The API creates a job and puts it on the queue; workers do the work.
- A human reviews the script and the final cut. The UI makes both easy.
- Keep it simple: no microservices, one backend codebase, one worker image.

## Stack
| Layer | Choice |
|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2 |
| Queue | Redis + RQ (runs inside Docker; RQ needs fork, so not natively on Windows) |
| Database | Postgres 16 |
| Frontend | Next.js 15 (App Router), TypeScript, Tailwind, shadcn/ui |
| Storage | `Storage` interface: `LocalStorage` (dev, ./data) and `R2Storage` (prod) |
| Secrets | `.env` in dev; Railway env vars in prod |
| Render | FFmpeg via `backend/app/render/assemble.py` (provided, already tested) |
| Dev env | docker-compose: api, worker, postgres, redis, web |

## Repo layout
```
faceless-studio/
  docker-compose.yml
  .env.example
  README.md
  SPEC.md
  backend/
    Dockerfile            # python:3.12-slim + ffmpeg + fonts-noto-core (Telugu)
    pyproject.toml
    alembic/
    app/
      main.py             # FastAPI app, CORS, routers
      config.py           # pydantic-settings, reads .env
      db.py
      models.py
      schemas.py
      storage.py          # Storage interface + Local + R2
      queue.py            # enqueue helpers
      routers/            # channels.py, videos.py, scenes.py, jobs.py
      services/
        claude_client.py  # script + scene generation
        sarvam_tts.py     # Telugu voice
      workers/
        script_job.py
        voice_job.py
        render_job.py
      render/
        assemble.py       # copy of the provided script, imported as a module
    tests/
  web/
    (Next.js app)
```

## Data model
- **channels**: id, name, language (`te-IN` | `en-IN` | `en-US`), tts_provider (`sarvam` | `elevenlabs`),
  voice_id, style_prompt (tone, audience, format rules), created_at
- **videos**: id, channel_id, topic, status, target_words (default 1500), script (text),
  title, description, tags (array), thumbnail_url, final_url, short_url, created_at, updated_at
- **scenes**: id, video_id, order, narration, visual_prompt, motion
  (`zoom_in|zoom_out|pan_left|pan_right|null`), audio_url, audio_duration, visual_url, visual_type (`image|video`)
- **jobs**: id, video_id, type (`script|voice|render`), status (`queued|running|done|failed`),
  attempts, error (text), log (text), created_at, finished_at

Video status flow: `draft → scripting → scripted → voicing → voiced → visuals_ready → rendering → rendered`
(`failed` from any step). `visuals_ready` = every scene has a visual_url.

## API (Phase 1)
| Method | Path | Does |
|---|---|---|
| POST | /channels | Create channel |
| GET | /channels | List |
| POST | /videos | Create video `{channel_id, topic, target_words}` and queue the script job |
| GET | /videos | List with status |
| GET | /videos/{id} | Video + scenes + latest jobs |
| PATCH | /videos/{id} | Edit script/title/description/tags |
| PATCH | /scenes/{id} | Edit narration, visual_prompt, motion |
| POST | /scenes/{id}/visual | Multipart upload of an image or video clip for that scene |
| POST | /scenes/{id}/voice | Re-voice just that scene |
| POST | /videos/{id}/voice | Queue voice job for all scenes missing audio |
| POST | /videos/{id}/render | Queue render (refuse with 409 if any scene lacks audio or visual) |
| GET | /jobs/{id} | Status + log |
| GET | /files/{path} | Serve files from LocalStorage in dev |

## Workers
**script_job**: call Claude (model `claude-sonnet-5-5`, configurable) with the channel style_prompt and topic.
Use structured JSON output returning:
`{title, description, tags[], script, scenes:[{narration, visual_prompt, motion}]}`.
Rules in the prompt: write narration in the channel language; visual prompts always in English;
hook in the first 15 seconds; one original angle or analysis, not a recap; 1 scene ≈ 8–15 seconds
of narration; vary motion; no medical/financial advice. Save to videos + scenes, status `scripted`.

**voice_job**: for each scene without audio, call TTS. Sarvam: Bulbul v3, language from channel,
max ~2,500 chars per request (split longer narration on sentence ends and concatenate the audio).
Check the current Sarvam docs for exact request fields; the API returns base64 audio.
Save `audio/{order:03d}.wav` to storage, store duration (ffprobe). Status `voiced`.

**render_job**: download the video's files into a temp project folder in the layout assemble.py expects
(`scenes.json`, `audio/`, `visuals/`, optional `music.mp3`), call assemble's functions (refactor `main()`
into a callable `assemble(project_dir, burn_subs=False, short_seconds=55, ...)`), upload
`final.mp4` and `short.mp4`, set status `rendered`. Stream ffmpeg progress lines into `jobs.log`.

All jobs: retry up to 2 times, write errors to `jobs.error`, set video status `failed` on final failure.

## Frontend (Phase 1)
1. **Channels page**: create/edit channel (name, language, TTS provider, voice, style prompt).
2. **Videos list**: table with topic, status badge, created, link.
3. **New video**: pick channel, topic, target words → creates and redirects.
4. **Video editor** (the main screen):
   - Header: title, status, buttons `Generate voice`, `Render`, progress from polling `/jobs` every 3 s.
   - Script tab: editable script + title/description/tags.
   - Scenes tab: one card per scene: narration (editable), visual prompt with a Copy button
     (for pasting into Google Flow / Midjourney), motion dropdown, audio player + re-voice,
     drag-and-drop visual upload with preview. Scenes missing a visual are highlighted.
   - Output tab: video player for final.mp4 and short.mp4, download links.
Clean, minimal UI; Telugu text must render (use Noto Sans Telugu).

## Config (.env.example)
```
DATABASE_URL=postgresql+psycopg://studio:studio@postgres:5432/studio
REDIS_URL=redis://redis:5439/0
STORAGE_BACKEND=local            # local | r2
LOCAL_STORAGE_DIR=/data
R2_ENDPOINT_URL=https://<account>.r2.cloudflarestorage.com
R2_ACCESS_KEY_ID=
R2_SECRET_ACCESS_KEY=
R2_BUCKET_NAME=faceless-studio
ANTHROPIC_API_KEY=
CLAUDE_MODEL=claude-sonnet-5-5
SARVAM_API_KEY=
NEXT_PUBLIC_API_URL=http://localhost:8000
```

## Phase 1 done when
- `docker compose up` starts everything on a Windows machine with Docker Desktop.
- I can create a Telugu channel, enter a topic, and get a script + scenes.
- Voice generates for all scenes; I can play each one.
- I upload one image/clip per scene, click Render, and get a playable 1080p final.mp4 and a vertical short.mp4.
- pytest covers: scene JSON parsing, TTS text splitting, render with fixture images + sine-wave audio.
- README explains setup in under 10 steps.

## Later phases (do not build now)
- Phase 2: image generation per scene, subtitles via Sarvam speech-to-text (SRT), thumbnail generator,
  YouTube OAuth + scheduled upload with synthetic-content disclosure, background music library.
- Phase 3: batch mode, multiple channels, analytics pull, Azure Container Apps deploy via Azure DevOps.