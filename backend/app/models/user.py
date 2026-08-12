"""User and Elo history models."""

import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, Relationship, SQLModel


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(SQLModel, table=True):
    """Persisted user record — created on first Firebase auth verification."""

    __tablename__ = "users"

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        primary_key=True,
        index=True,
        nullable=False,
    )
    # auth_id = Firebase UID (sub claim from the JWT)
    auth_id: str = Field(unique=True, index=True, max_length=128)
    display_name: str = Field(default="Anonymous", max_length=64)
    email: str = Field(default="", max_length=256)
    avatar_url: Optional[str] = Field(default=None, max_length=512)

    # Elo & progression
    elo: int = Field(default=1000)
    wins: int = Field(default=0)
    losses: int = Field(default=0)
    draws: int = Field(default=0)
    current_streak: int = Field(default=0)    # +N win streak, -N loss streak
    best_streak: int = Field(default=0)
    total_matches: int = Field(default=0)

    # Tier label (Bronze / Silver / Gold / Platinum / Diamond)
    tier: str = Field(default="Bronze", max_length=32)

    created_at: datetime = Field(default_factory=_utcnow)
    updated_at: datetime = Field(default_factory=_utcnow)

    # Relationships
    rival: Optional["Rival"] = Relationship(back_populates="user")  # type: ignore[name-defined]
    matches: list["Match"] = Relationship(back_populates="user")  # type: ignore[name-defined]
    elo_history: list["EloHistory"] = Relationship(back_populates="user")


class EloHistory(SQLModel, table=True):
    """One record per match — tracks Elo progression over time."""

    __tablename__ = "elo_history"

    id: int = Field(default=None, primary_key=True)
    user_id: uuid.UUID = Field(foreign_key="users.id", index=True)
    match_id: uuid.UUID = Field(foreign_key="matches.id", index=True)
    elo_before: int
    elo_after: int
    delta: int
    recorded_at: datetime = Field(default_factory=_utcnow)

    user: Optional[User] = Relationship(back_populates="elo_history")
