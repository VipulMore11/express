"""Integration tests for the Matches API endpoints.

Uses FastAPI's TestClient with an in-memory SQLite database.
The dev auth mock accepts any Bearer token string as the user ID.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlmodel import SQLModel

from app.database import get_async_session
from app.main import app

# ── Test DB setup ─────────────────────────────────────────────────────────────

TEST_DATABASE_URL = "sqlite+aiosqlite:///./test_matches.db"

test_engine = create_async_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
)
TestAsyncSession = async_sessionmaker(
    bind=test_engine, class_=AsyncSession, expire_on_commit=False
)


async def override_get_db():
    async with TestAsyncSession() as session:
        yield session


@pytest.fixture(scope="module", autouse=True)
def setup_test_db():
    import asyncio

    async def _setup():
        import app.models  # noqa: F401
        async with test_engine.begin() as conn:
            await conn.run_sync(SQLModel.metadata.create_all)

    asyncio.get_event_loop().run_until_complete(_setup())

    app.dependency_overrides[get_async_session] = override_get_db
    yield
    asyncio.get_event_loop().run_until_complete(test_engine.dispose())
    app.dependency_overrides.clear()

    import os
    if os.path.exists("test_matches.db"):
        os.remove("test_matches.db")


# ── Helpers ───────────────────────────────────────────────────────────────────

def auth_headers(user_id: str = "test-user-001") -> dict:
    """Dev mock auth — any Bearer value becomes the user's auth_id."""
    return {"Authorization": f"Bearer {user_id}"}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


# ── Tests ─────────────────────────────────────────────────────────────────────

def test_health_check(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_create_match(client):
    resp = client.post(
        "/api/v1/matches",
        json={"game": "connect-four"},
        headers=auth_headers("player-1"),
    )
    assert resp.status_code == 201
    data = resp.json()
    assert "match_id" in data
    assert data["status"] == "active"
    assert data["turn"] == "player"
    assert len(data["board"]) == 6
    assert len(data["board"][0]) == 7


def test_create_match_requires_auth(client):
    resp = client.post("/api/v1/matches", json={"game": "connect-four"})
    assert resp.status_code == 403  # No auth header → forbidden


def test_submit_valid_move(client):
    # Create a match first
    create_resp = client.post(
        "/api/v1/matches",
        json={"game": "connect-four"},
        headers=auth_headers("player-2"),
    )
    match_id = create_resp.json()["match_id"]

    # Submit a valid move
    move_resp = client.post(
        f"/api/v1/matches/{match_id}/moves",
        json={"column": 3},
        headers=auth_headers("player-2"),
    )
    assert move_resp.status_code == 200
    data = move_resp.json()
    assert data["match_id"] == match_id
    assert data["player_move"]["column"] == 3
    assert data["rival_move"] is not None or data["status"] == "completed"


def test_submit_invalid_column(client):
    create_resp = client.post(
        "/api/v1/matches",
        json={"game": "connect-four"},
        headers=auth_headers("player-3"),
    )
    match_id = create_resp.json()["match_id"]

    resp = client.post(
        f"/api/v1/matches/{match_id}/moves",
        json={"column": 99},
        headers=auth_headers("player-3"),
    )
    assert resp.status_code == 422  # Pydantic validation rejects column > 6


def test_get_match_state(client):
    create_resp = client.post(
        "/api/v1/matches",
        json={"game": "connect-four"},
        headers=auth_headers("player-4"),
    )
    match_id = create_resp.json()["match_id"]

    get_resp = client.get(
        f"/api/v1/matches/{match_id}",
        headers=auth_headers("player-4"),
    )
    assert get_resp.status_code == 200
    assert get_resp.json()["match_id"] == match_id


def test_forfeit_match(client):
    create_resp = client.post(
        "/api/v1/matches",
        json={"game": "connect-four"},
        headers=auth_headers("player-5"),
    )
    match_id = create_resp.json()["match_id"]

    forfeit_resp = client.post(
        f"/api/v1/matches/{match_id}/forfeit",
        headers=auth_headers("player-5"),
    )
    assert forfeit_resp.status_code == 200
    data = forfeit_resp.json()
    assert data["result"] == "forfeit"
    assert data["status"] == "completed"


def test_match_history_empty_initially(client):
    resp = client.get(
        "/api/v1/matches",
        headers=auth_headers("brand-new-user"),
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 0
    assert data["items"] == []


def test_match_history_after_match(client):
    headers = auth_headers("history-user")
    # Create and forfeit a match
    create_resp = client.post("/api/v1/matches", json={"game": "connect-four"}, headers=headers)
    match_id = create_resp.json()["match_id"]
    client.post(f"/api/v1/matches/{match_id}/forfeit", headers=headers)

    resp = client.get("/api/v1/matches", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] >= 1
