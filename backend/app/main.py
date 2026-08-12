"""Rival Backend — FastAPI application factory.

Run locally:
    uvicorn app.main:app --reload --port 8000

API docs (auto-generated):
    http://localhost:8000/docs         (Swagger UI)
    http://localhost:8000/redoc        (ReDoc)
    http://localhost:8000/openapi.json (raw schema for openapi-typescript)
"""

from contextlib import asynccontextmanager
from typing import AsyncGenerator

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.database import create_db_and_tables
from app.routers import auth, coach, leaderboard, matches, profile, rivals

settings = get_settings()
logger = structlog.get_logger(__name__)


# ── Lifespan ──────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    """Run startup/shutdown tasks."""
    logger.info("startup", env=settings.ENV, db=settings.DATABASE_URL.split("://")[0])
    await create_db_and_tables()
    logger.info("database tables ready")
    yield
    logger.info("shutdown")


# ── App factory ───────────────────────────────────────────────────────────────

app = FastAPI(
    title="Rival API",
    description=(
        "Backend API for **Rival** — 1v1 AI games platform.\n\n"
        "All endpoints require a Bearer token in the `Authorization` header.\n"
        "In development (no Firebase project configured), any non-empty token string is accepted."
    ),
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)


# ── CORS ──────────────────────────────────────────────────────────────────────

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Health check ──────────────────────────────────────────────────────────────

@app.get("/health", tags=["Meta"], summary="Health check")
async def health() -> JSONResponse:
    """Liveness probe — returns 200 OK if the service is up."""
    return JSONResponse({"status": "ok", "version": "0.1.0", "env": settings.ENV})


@app.get("/", tags=["Meta"], include_in_schema=False)
async def root() -> JSONResponse:
    return JSONResponse({"message": "Rival API — see /docs for the full API reference."})


# ── Routers ───────────────────────────────────────────────────────────────────

API_PREFIX = "/api/v1"

app.include_router(auth.router,        prefix=API_PREFIX)
app.include_router(matches.router,     prefix=API_PREFIX)
app.include_router(profile.router,     prefix=API_PREFIX)
app.include_router(rivals.router,      prefix=API_PREFIX)
app.include_router(leaderboard.router, prefix=API_PREFIX)
app.include_router(coach.router,       prefix=API_PREFIX)
