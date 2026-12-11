# Faceless Studio

Faceless YouTube channel automation — turn a topic into a finished YouTube video.

## Stack

| Layer | Choice |
|-------|--------|
| Backend | Python 3.12, FastAPI, SQLAlchemy 2.0, Alembic |
| Queue | Redis + RQ |
| Database | Postgres 16 |
| Frontend | Next.js 15, TypeScript, Tailwind |
| Storage | LocalStorage (dev) / R2 (prod) |
| Render | FFmpeg via `backend/app/render/assemble.py` |

## Milestone 1 — Scaffold + Deploy

1. Clone this repo
2. `cp .env.example .env` — fill in your keys
3. `docker compose up` — starts api, web, postgres, redis
4. Open http://localhost:3000 → redirects to /login
5. Login with any credentials → see empty dashboard

## Railway Deployment

1. Create GitHub repo `faceless-studio` and push this code
2. In Railway: New Project → Deploy from GitHub repo → select `faceless-studio`
3. Add services: Postgres, Redis
4. Add web services from same repo:
   - `api` → root dir `backend`, start `uvicorn app.main:app --host 0.0.0.0 --port 8000`
   - `web` → root dir `web`, start `npm run dev`
   - `worker` → root dir `backend`, start `python -m workers.worker`
5. Set environment variables (see `.env.example`)
6. Add Railway domains → copy public URL

## License

MIT