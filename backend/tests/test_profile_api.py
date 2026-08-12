"""Integration tests for the Profile and Leaderboard APIs."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlmodel import SQLModel

from app.database import get_async_session
from app.main import app

TEST_DATABASE_URL = "sqlite+aiosqlite:///./test_profile.db"

test_engine = create_async_engine(
    TEST_DATABASE_URL, connect_args={"check_same_thread": False}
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
    if os.path.exists("test_profile.db"):
        os.remove("test_profile.db")


def auth_headers(user_id: str) -> dict:
    return {"Authorization": f"Bearer {user_id}"}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


# ── Auth / verify ─────────────────────────────────────────────────────────────

def test_verify_token_creates_user(client):
    resp = client.post("/api/v1/auth/verify", headers=auth_headers("new-user-abc"))
    assert resp.status_code == 200
    data = resp.json()
    assert data["auth_id"] == "new-user-abc"
    assert data["elo"] == 1000
    assert data["tier"] == "Silver"


def test_verify_token_idempotent(client):
    """Calling /verify twice for same user should return same id."""
    h = auth_headers("idempotent-user")
    resp1 = client.post("/api/v1/auth/verify", headers=h)
    resp2 = client.post("/api/v1/auth/verify", headers=h)
    assert resp1.json()["id"] == resp2.json()["id"]


def test_get_me_alias(client):
    resp = client.get("/api/v1/auth/me", headers=auth_headers("me-user"))
    assert resp.status_code == 200
    assert "elo" in resp.json()


# ── Profile ───────────────────────────────────────────────────────────────────

def test_get_my_profile(client):
    resp = client.get("/api/v1/profile/me", headers=auth_headers("profile-user"))
    assert resp.status_code == 200
    data = resp.json()
    assert "win_rate" in data
    assert "best_streak" in data
    assert data["elo"] == 1000


def test_update_display_name(client):
    resp = client.patch(
        "/api/v1/profile/me",
        json={"display_name": "The Challenger"},
        headers=auth_headers("rename-user"),
    )
    assert resp.status_code == 200
    assert resp.json()["display_name"] == "The Challenger"


def test_get_public_profile(client):
    # Create a user first via verify
    verify_resp = client.post("/api/v1/auth/verify", headers=auth_headers("public-profile-user"))
    user_id = verify_resp.json()["id"]

    resp = client.get(
        f"/api/v1/profile/{user_id}",
        headers=auth_headers("another-user"),
    )
    assert resp.status_code == 200
    data = resp.json()
    # Public profile should not expose email
    assert "email" not in data


def test_get_nonexistent_profile_returns_404(client):
    import uuid
    resp = client.get(
        f"/api/v1/profile/{uuid.uuid4()}",
        headers=auth_headers("any-user"),
    )
    assert resp.status_code == 404


# ── Rivals ────────────────────────────────────────────────────────────────────

def test_get_rival_before_match_returns_404(client):
    """No rival exists before first match — should get 404 with helpful message."""
    resp = client.get("/api/v1/rivals/me", headers=auth_headers("no-match-user"))
    assert resp.status_code == 404
    assert "start a match" in resp.json()["detail"].lower()


def test_get_rival_after_match(client):
    h = auth_headers("rival-test-user")
    # Start a match (creates rival)
    client.post("/api/v1/matches", json={"game": "connect-four"}, headers=h)
    resp = client.get("/api/v1/rivals/me", headers=h)
    assert resp.status_code == 200
    data = resp.json()
    assert data["name"] == "NOVA-7"
    assert "fresh_dialogue" in data


def test_mirror_mode_requires_20_matches(client):
    resp = client.post("/api/v1/rivals/me/trigger-mirror", headers=auth_headers("mirror-user"))
    # Should fail: 0 or fewer than 20 matches
    assert resp.status_code in (403, 404)


# ── Leaderboard ───────────────────────────────────────────────────────────────

def test_leaderboard_returns_list(client):
    resp = client.get("/api/v1/leaderboard", headers=auth_headers("lb-user"))
    assert resp.status_code == 200
    data = resp.json()
    assert "entries" in data
    assert "total_players" in data
    assert "current_user_rank" in data


def test_leaderboard_sorted_by_elo(client):
    resp = client.get("/api/v1/leaderboard", headers=auth_headers("lb-user"))
    entries = resp.json()["entries"]
    elos = [e["elo"] for e in entries]
    assert elos == sorted(elos, reverse=True)


# ── Coach ─────────────────────────────────────────────────────────────────────

def test_coach_summary_pending_after_match(client):
    h = auth_headers("coach-test-user")
    create_resp = client.post("/api/v1/matches", json={"game": "connect-four"}, headers=h)
    match_id = create_resp.json()["match_id"]
    forfeit_resp = client.post(f"/api/v1/matches/{match_id}/forfeit", headers=h)
    assert forfeit_resp.status_code == 200

    coach_resp = client.get(f"/api/v1/coach/{match_id}", headers=h)
    assert coach_resp.status_code == 200
    assert coach_resp.json()["status"] in ("pending", "ready")
