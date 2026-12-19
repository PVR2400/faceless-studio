"""FastAPI application for Faceless Studio."""
import hmac
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import settings

log = logging.getLogger(__name__)

# Reachable without the API key: health checks and Google's OAuth redirect
# (that request comes from the user's browser via Google, protected by `state`).
OPEN_PATHS = {"/health", "/publish/youtube/callback"}


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not settings.API_SECRET:
        log.warning("API_SECRET is not set — the API is OPEN to anyone who finds its URL")
    yield


app = FastAPI(
    title="Faceless Studio API",
    description="API for faceless YouTube channel automation",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS — allow frontend origins (configure in Railway via env var)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.middleware("http")
async def require_api_key(request: Request, call_next):
    """Only the web app (which checks the user's login) may call the API."""
    secret = settings.API_SECRET
    if secret and request.method != "OPTIONS" and request.url.path not in OPEN_PATHS:
        got = request.headers.get("x-api-key", "")
        if not hmac.compare_digest(got.encode(), secret.encode()):
            return JSONResponse({"detail": "Unauthorized"}, status_code=401)
    return await call_next(request)


# Routers
from .routers import channels, files, jobs, music, publish, scenes, series, shots, videos  # noqa: E402

app.include_router(music.router)
app.include_router(channels.router)
app.include_router(videos.router)
app.include_router(scenes.router)
app.include_router(jobs.router)
app.include_router(files.router)
app.include_router(shots.router)
app.include_router(publish.router)
app.include_router(series.router)


@app.get("/health", tags=["root"])
async def health() -> dict:
    return {"status": "ok", "service": "faceless-studio-api"}