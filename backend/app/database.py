"""Async database engine and session factory.

Uses SQLite (aiosqlite) by default for zero-setup local development.
Swap DATABASE_URL to postgresql+asyncpg://... for Cloud SQL / production.
"""

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlmodel import SQLModel

from app.config import get_settings

settings = get_settings()

# ── Engine ────────────────────────────────────────────────────────────────────
# check_same_thread=False is required for SQLite used with async
_connect_args = {"check_same_thread": False} if "sqlite" in settings.DATABASE_URL else {}

engine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.is_dev,          # SQL query logging in dev
    future=True,
    connect_args=_connect_args,
)

# ── Session factory ───────────────────────────────────────────────────────────
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


async def create_db_and_tables() -> None:
    """Called once at application startup to create all SQLModel tables."""
    # Import all models so SQLModel metadata is populated before create_all
    import app.models  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)


async def get_async_session() -> AsyncSession:  # type: ignore[return]
    """Dependency: yields a new DB session per request, auto-closed on exit."""
    async with AsyncSessionLocal() as session:
        yield session
