"""Profile Pydantic schemas."""

import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class ProfileResponse(BaseModel):
    """Full player profile returned from GET /profile/me."""

    id: uuid.UUID
    display_name: str
    email: str
    avatar_url: Optional[str]
    elo: int
    tier: str
    wins: int
    losses: int
    draws: int
    total_matches: int
    win_rate: float              # derived: wins / total_matches * 100
    current_streak: int
    best_streak: int
    created_at: datetime

    model_config = {"from_attributes": False}


class PublicProfileResponse(BaseModel):
    """Public profile — strips private fields."""

    id: uuid.UUID
    display_name: str
    avatar_url: Optional[str]
    elo: int
    tier: str
    wins: int
    losses: int
    total_matches: int
    win_rate: float

    model_config = {"from_attributes": False}


class ProfileUpdateRequest(BaseModel):
    """Body for PATCH /profile/me."""

    display_name: Optional[str] = Field(default=None, max_length=64)
    avatar_url: Optional[str] = Field(default=None, max_length=512)
