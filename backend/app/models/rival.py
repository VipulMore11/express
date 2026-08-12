"""Rival (AI opponent) model — one per user."""

import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, Dict, Optional

from sqlalchemy import Column
from sqlalchemy.dialects.sqlite import JSON
from sqlmodel import Field, Relationship, SQLModel

if TYPE_CHECKING:
    from app.models.user import User


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Rival(SQLModel, table=True):
    """Persistent AI rival assigned to a user.

    personality_type controls the move engine bias and dialogue tone.
    memory_state is a JSON bag of facts the Rival has "noticed" about the
    player (favourite opening column, tilt patterns, win streaks etc.).
    style_profile is derived by the Mirror Mode batch job from match history.
    """

    __tablename__ = "rivals"

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        primary_key=True,
        nullable=False,
    )
    user_id: uuid.UUID = Field(foreign_key="users.id", unique=True, index=True)

    # Identity
    name: str = Field(default="NOVA-7", max_length=64)
    personality_type: str = Field(default="calculated", max_length=32)
    # calculated | aggressive | trickster | champion | mirror
    avatar_key: str = Field(default="nova", max_length=64)

    # Progression
    level: int = Field(default=1)
    matches_played: int = Field(default=0)
    matches_won: int = Field(default=0)

    # JSONB / JSON columns
    memory_state: Optional[Dict[str, Any]] = Field(
        default=None, sa_column=Column(JSON)
    )
    style_profile: Optional[Dict[str, Any]] = Field(
        default=None, sa_column=Column(JSON)
    )

    # Mirror Mode
    mirror_unlocked: bool = Field(default=False)

    # Narrative
    last_dialogue: Optional[str] = Field(default=None, max_length=512)
    dialogue_context: Optional[str] = Field(default=None, max_length=128)

    created_at: datetime = Field(default_factory=_utcnow)
    updated_at: datetime = Field(default_factory=_utcnow)

    # Relationships
    user: Optional["User"] = Relationship(back_populates="rival")
