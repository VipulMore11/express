"""Application settings loaded from environment variables / .env file."""

from functools import lru_cache
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── App ──────────────────────────────────────────────────────────────
    ENV: str = "development"
    SECRET_KEY: str = "dev-secret-change-me"
    ALLOWED_ORIGINS: str = "http://localhost:3000"

    @field_validator("ALLOWED_ORIGINS", mode="before")
    @classmethod
    def split_origins(cls, v: str) -> str:
        """Allow comma-separated string — kept as str, parsed in main.py."""
        return v

    @property
    def cors_origins(self) -> List[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]

    # ── Database ─────────────────────────────────────────────────────────
    DATABASE_URL: str = "sqlite+aiosqlite:///./rival_dev.db"

    # ── Redis ─────────────────────────────────────────────────────────────
    REDIS_URL: str = ""  # empty → use in-memory fallback

    # ── Firebase ─────────────────────────────────────────────────────────
    FIREBASE_PROJECT_ID: str = ""  # empty → use dev mock verifier
    FIREBASE_SERVICE_ACCOUNT_JSON: str = ""

    # ── Gemini AI ─────────────────────────────────────────────────────────
    GEMINI_API_KEY: str = ""  # Required — get from https://aistudio.google.com/apikey
    GEMINI_MODEL: str = "gemini-2.5-flash"  # Model for game AI moves

    # ── Vertex AI / LLM (coach summaries) ─────────────────────────────────
    VERTEX_AI_PROJECT: str = ""
    VERTEX_AI_LOCATION: str = "us-central1"
    VERTEX_AI_MODEL: str = "gemini-2.5-flash"

    # ── Elo ───────────────────────────────────────────────────────────────
    ELO_K_FACTOR: int = 32
    ELO_SHADOW_MULTIPLIER: float = 1.07

    # ── Derived helpers ───────────────────────────────────────────────────
    @property
    def is_dev(self) -> bool:
        return self.ENV == "development"

    @property
    def firebase_enabled(self) -> bool:
        return bool(self.FIREBASE_PROJECT_ID)

    @property
    def redis_enabled(self) -> bool:
        return bool(self.REDIS_URL)

    @property
    def llm_enabled(self) -> bool:
        return bool(self.VERTEX_AI_PROJECT)

    @property
    def gemini_enabled(self) -> bool:
        return bool(self.GEMINI_API_KEY)


@lru_cache
def get_settings() -> Settings:
    return Settings()
