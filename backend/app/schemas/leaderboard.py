"""Leaderboard Pydantic schemas."""

import uuid
from typing import List, Optional

from pydantic import BaseModel


class LeaderboardEntry(BaseModel):
    rank: int
    user_id: uuid.UUID
    display_name: str
    avatar_url: Optional[str]
    elo: int
    tier: str
    wins: int
    total_matches: int
    win_rate: float
    is_current_user: bool = False


class LeaderboardResponse(BaseModel):
    entries: List[LeaderboardEntry]
    current_user_rank: Optional[int]   # null if user not in top N
    total_players: int
    page: int
    page_size: int
