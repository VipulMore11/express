"""Coach summary Pydantic schemas."""

import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class CoachSummaryResponse(BaseModel):
    """Returned from GET /coach/{matchId}."""

    match_id: uuid.UUID
    status: str   # "pending" | "ready" | "failed"
    summary_text: Optional[str]
    highlight_positive: Optional[str]
    highlight_improvement: Optional[str]
    model_used: Optional[str]
    generated_at: Optional[datetime]

    model_config = {"from_attributes": True}


class RivalDialogueResponse(BaseModel):
    """Inline dialogue returned as part of match events."""

    rival_name: str
    personality: str
    line: str
    context: str   # "pre_match" | "mid_game" | "post_win" | "post_loss"
