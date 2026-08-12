"""FastAPI dependency functions.

Provides:
  get_db          — yields an AsyncSession per request
  get_current_user — verifies the Bearer token, returns the User ORM object
                     (creates the user on first-ever login)
"""

from __future__ import annotations

import uuid
from typing import AsyncGenerator

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.database import get_async_session
from app.models.user import User
from app.services.auth_service import verify_token

# ── DB session ────────────────────────────────────────────────────────────────

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async for session in get_async_session():
        yield session


# ── Auth ──────────────────────────────────────────────────────────────────────

_bearer_scheme = HTTPBearer(auto_error=True)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(_bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Verify JWT and return the current User ORM object.

    Creates a new User row on first-ever login (upsert-style).
    Raises HTTP 401 if the token is invalid.
    """
    raw_token = credentials.credentials

    try:
        payload = await verify_token(raw_token)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    if not payload.sub:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token: missing sub claim.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Look up user by Firebase UID
    result = await db.execute(select(User).where(User.auth_id == payload.sub))
    user = result.scalar_one_or_none()

    if user is None:
        # First login — create the user record
        user = User(
            id=uuid.uuid4(),
            auth_id=payload.sub,
            display_name=payload.name or "Anonymous",
            email=payload.email or "",
            avatar_url=payload.picture,
            elo=1000,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)

    return user
