"""Auth-related Pydantic schemas."""

import uuid
from typing import Optional

from pydantic import BaseModel, EmailStr, Field


class TokenPayload(BaseModel):
    """Claims extracted from a verified Firebase / dev JWT."""

    sub: str  # Firebase UID
    email: Optional[str] = None
    name: Optional[str] = None
    picture: Optional[str] = None


class UserCreateRequest(BaseModel):
    """Body sent when creating a user record after first-time auth."""

    auth_id: str = Field(..., max_length=128)
    display_name: str = Field(default="Anonymous", max_length=64)
    email: str = Field(default="", max_length=256)
    avatar_url: Optional[str] = Field(default=None, max_length=512)


class UserResponse(BaseModel):
    """Public user representation returned from /auth/verify."""

    id: uuid.UUID
    auth_id: str
    display_name: str
    email: str
    avatar_url: Optional[str]
    elo: int
    tier: str
    wins: int
    losses: int
    total_matches: int
    current_streak: int

    model_config = {"from_attributes": True}
