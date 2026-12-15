"""FastAPI application for Faceless Studio."""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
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

# Routers
from .routers import channels, files, jobs, music, publish, scenes, shots, videos  # noqa: E402

app.include_router(music.router)
app.include_router(channels.router)
app.include_router(videos.router)
app.include_router(scenes.router)
app.include_router(jobs.router)
app.include_router(files.router)
app.include_router(shots.router)
app.include_router(publish.router)


@app.get("/health", tags=["root"])
async def health() -> dict:
    return {"status": "ok", "service": "faceless-studio-api"}