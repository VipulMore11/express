"""Coach summary model."""

import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Optional

from sqlmodel import Field, Relationship, SQLModel

if TYPE_CHECKING:
    from app.models.match import Match


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class CoachSummary(SQLModel, table=True):
    """LLM-generated post-match coaching summary, one per match."""

    __tablename__ = "coach_summaries"

    id: int = Field(default=None, primary_key=True)
    match_id: uuid.UUID = Field(foreign_key="matches.id", unique=True, index=True)

    # Status: pending | ready | failed
    status: str = Field(default="pending", max_length=16)

    # Full coaching text (Rival's voice)
    summary_text: Optional[str] = Field(default=None)

    # Structured highlights extracted from the summary
    # "You played well when…" and "Watch out for…"
    highlight_positive: Optional[str] = Field(default=None, max_length=512)
    highlight_improvement: Optional[str] = Field(default=None, max_length=512)

    model_used: Optional[str] = Field(default=None, max_length=128)

    generated_at: Optional[datetime] = Field(default=None)
    created_at: datetime = Field(default_factory=_utcnow)

    match: Optional["Match"] = Relationship(back_populates="coach_summary")
