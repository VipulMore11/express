"""Match and Move models."""

import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, Dict, List, Optional

from sqlalchemy import Column
from sqlalchemy.dialects.sqlite import JSON
from sqlmodel import Field, Relationship, SQLModel

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.rival import Rival
    from app.models.coach import CoachSummary


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Match(SQLModel, table=True):
    """One complete game session between a user and their AI Rival."""

    __tablename__ = "matches"

    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        primary_key=True,
        nullable=False,
    )
    user_id: uuid.UUID = Field(foreign_key="users.id", index=True)
    rival_id: uuid.UUID = Field(foreign_key="rivals.id", index=True)

    game: str = Field(default="connect-four", max_length=64)

    # Status: pending | active | completed | forfeited | draw
    status: str = Field(default="active", max_length=32)

    # Result: player_win | rival_win | draw | forfeit | null (in progress)
    result: Optional[str] = Field(default=None, max_length=32)

    # Elo bookkeeping
    player_elo_before: int = Field(default=1000)
    rival_elo_snapshot: int = Field(default=1000)
    elo_delta: Optional[int] = Field(default=None)

    # Full move log stored as JSON for V1 simplicity
    # Format: [{"seq": 0, "actor": "player"|"rival", "column": 3, "ts": "ISO"}]
    move_log: Optional[List[Dict[str, Any]]] = Field(
        default=None, sa_column=Column(JSON)
    )

    # Board snapshot at end (6×7 2D array)
    final_board: Optional[List[List[Optional[str]]]] = Field(
        default=None, sa_column=Column(JSON)
    )

    duration_seconds: Optional[int] = Field(default=None)
    started_at: datetime = Field(default_factory=_utcnow)
    ended_at: Optional[datetime] = Field(default=None)

    # Relationships
    user: Optional["User"] = Relationship(back_populates="matches")
    coach_summary: Optional["CoachSummary"] = Relationship(back_populates="match")
    moves: List["Move"] = Relationship(back_populates="match")


class Move(SQLModel, table=True):
    """Individual move record (alternative to embedding in move_log JSON)."""

    __tablename__ = "moves"

    id: int = Field(default=None, primary_key=True)
    match_id: uuid.UUID = Field(foreign_key="matches.id", index=True)

    seq: int  # 0-based move sequence number
    actor: str = Field(max_length=16)      # "player" | "rival"
    move_data: Dict[str, Any] = Field(sa_column=Column(JSON))
    # For Connect Four: {"column": 3, "row": 5}

    timestamp: datetime = Field(default_factory=_utcnow)

    match: Optional[Match] = Relationship(back_populates="moves")
