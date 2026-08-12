"""Coach router — /api/v1/coach

GET /coach/{matchId}   Get the post-match AI coach summary (polls until ready).
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.dependencies import get_current_user, get_db
from app.models.coach import CoachSummary
from app.models.match import Match
from app.models.user import User
from app.schemas.coach import CoachSummaryResponse

router = APIRouter(prefix="/coach", tags=["Coach"])


@router.get(
    "/{match_id}",
    response_model=CoachSummaryResponse,
    summary="Get coach summary",
    description=(
        "Returns the AI coach summary for a completed match. "
        "The summary is generated asynchronously after match end; "
        "poll this endpoint until status='ready'. "
        "Typical generation time: 2–5 seconds (stub: instant)."
    ),
)
async def get_coach_summary(
    match_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CoachSummaryResponse:
    # Verify the match belongs to this user
    match_result = await db.execute(select(Match).where(Match.id == match_id))
    match_obj = match_result.scalar_one_or_none()
    if match_obj is None or match_obj.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found.")

    summary_result = await db.execute(
        select(CoachSummary).where(CoachSummary.match_id == match_id)
    )
    summary = summary_result.scalar_one_or_none()

    if summary is None:
        # Summary not yet created — match may have just ended
        return CoachSummaryResponse(
            match_id=match_id,
            status="pending",
            summary_text=None,
            highlight_positive=None,
            highlight_improvement=None,
            model_used=None,
            generated_at=None,
        )

    return CoachSummaryResponse(
        match_id=summary.match_id,
        status=summary.status,
        summary_text=summary.summary_text,
        highlight_positive=summary.highlight_positive,
        highlight_improvement=summary.highlight_improvement,
        model_used=summary.model_used,
        generated_at=summary.generated_at,
    )
