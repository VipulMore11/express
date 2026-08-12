"""Leaderboard router — /api/v1/leaderboard

GET /leaderboard   Top N players by Elo, with current user's rank highlighted.
"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import func, select

from app.dependencies import get_current_user, get_db
from app.models.user import User
from app.schemas.leaderboard import LeaderboardEntry, LeaderboardResponse

router = APIRouter(prefix="/leaderboard", tags=["Leaderboard"])


@router.get(
    "",
    response_model=LeaderboardResponse,
    summary="Get leaderboard",
    description=(
        "Returns the top players sorted by Elo (descending). "
        "The current user's entry is highlighted via is_current_user=true. "
        "If the user is not in the top page, their rank is returned in current_user_rank."
    ),
)
async def get_leaderboard(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> LeaderboardResponse:
    offset = (page - 1) * page_size

    # Total player count
    count_result = await db.execute(select(func.count()).select_from(User))
    total_players = count_result.scalar_one()

    # Top N users by Elo
    users_result = await db.execute(
        select(User).order_by(User.elo.desc()).offset(offset).limit(page_size)
    )
    users = users_result.scalars().all()

    entries = []
    current_user_in_page = False
    for rank_offset, user in enumerate(users):
        rank = offset + rank_offset + 1
        is_current = user.id == current_user.id
        if is_current:
            current_user_in_page = True
        win_rate = round(user.wins / user.total_matches * 100, 1) if user.total_matches > 0 else 0.0
        entries.append(
            LeaderboardEntry(
                rank=rank,
                user_id=user.id,
                display_name=user.display_name,
                avatar_url=user.avatar_url,
                elo=user.elo,
                tier=user.tier,
                wins=user.wins,
                total_matches=user.total_matches,
                win_rate=win_rate,
                is_current_user=is_current,
            )
        )

    # Compute current user's global rank if not in this page
    current_user_rank: int | None = None
    if current_user_in_page:
        for e in entries:
            if e.is_current_user:
                current_user_rank = e.rank
    else:
        # Count users with higher Elo
        rank_result = await db.execute(
            select(func.count()).select_from(User).where(User.elo > current_user.elo)
        )
        ahead = rank_result.scalar_one()
        current_user_rank = ahead + 1

    return LeaderboardResponse(
        entries=entries,
        current_user_rank=current_user_rank,
        total_players=total_players,
        page=page,
        page_size=page_size,
    )
