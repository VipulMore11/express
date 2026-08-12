"""Match and Move Pydantic schemas."""

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# ── Request schemas ──────────────────────────────────────────────────────────

class MatchCreateRequest(BaseModel):
    """Body for POST /matches — start a new match."""

    game: str = Field(default="connect-four", examples=["connect-four", "tic-tac-toe", "rps"])


class MoveRequest(BaseModel):
    """Body for POST /matches/{matchId}/moves — submit a player move.

    The move_data dict varies by game type:
      - Connect Four:  {"column": 3}
      - Tic-Tac-Toe:   {"row": 1, "col": 2}
      - RPS:            {"choice": "rock"}
    """

    move_data: Dict[str, Any] = Field(
        ..., description="Game-specific move data"
    )


# ── Board & move sub-schemas ─────────────────────────────────────────────────

class MoveSummary(BaseModel):
    """One move entry as returned in history."""

    seq: int
    actor: str        # "player" | "rival"
    move_data: Dict[str, Any]
    timestamp: datetime


class RivalSnapshot(BaseModel):
    """Minimal Rival info embedded in match responses."""

    id: uuid.UUID
    name: str
    personality_type: str
    level: int
    last_dialogue: Optional[str]

    model_config = {"from_attributes": True}


# ── Response schemas ─────────────────────────────────────────────────────────

class MatchResponse(BaseModel):
    """Full match state returned after creation or after a move."""

    match_id: uuid.UUID
    game: str
    status: str
    result: Optional[str]
    board: List[List[Optional[str]]]   # 6×7 array; "player"|"rival"|null
    turn: str                          # "player" | "rival" | "ended"
    move_count: int
    rival: RivalSnapshot
    player_elo: int
    started_at: datetime
    ended_at: Optional[datetime]
    message: str                       # human-readable status line

    model_config = {"from_attributes": False}


class MoveResponse(BaseModel):
    """Returned after a successful move submission."""

    match_id: uuid.UUID
    player_move: Dict[str, Any]   # {"column": 3, "row": 5}
    rival_move: Optional[Dict[str, Any]]  # null if game ended on player's move
    board: List[List[Optional[str]]]
    status: str
    result: Optional[str]
    turn: str
    move_count: int
    message: str
    elo_delta: Optional[int]      # populated only when match ends


class MatchSummary(BaseModel):
    """Abbreviated match record used in match history list."""

    match_id: uuid.UUID
    game: str
    status: str
    result: Optional[str]
    rival_name: str
    move_count: int
    duration_seconds: Optional[int]
    elo_delta: Optional[int]
    started_at: datetime
    ended_at: Optional[datetime]

    model_config = {"from_attributes": False}


class MatchListResponse(BaseModel):
    items: List[MatchSummary]
    total: int
    page: int
    page_size: int
