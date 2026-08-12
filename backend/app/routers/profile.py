"""Profile router — /api/v1/profile

GET    /profile/me           Full profile of the current user
PATCH  /profile/me           Update display name / avatar
GET    /profile/{userId}     Public profile of another user
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.dependencies import get_current_user, get_db
from app.models.user import User
from app.schemas.profile import (
    ProfileResponse,
    ProfileUpdateRequest,
    PublicProfileResponse,
)

router = APIRouter(prefix="/profile", tags=["Profile"])


def _win_rate(user: User) -> float:
    if user.total_matches == 0:
        return 0.0
    return round(user.wins / user.total_matches * 100, 1)


@router.get(
    "/me",
    response_model=ProfileResponse,
    summary="Get my profile",
    description="Returns the full profile of the authenticated user including Elo, streaks, and stats.",
)
async def get_my_profile(
    current_user: User = Depends(get_current_user),
) -> ProfileResponse:
    return ProfileResponse(
        id=current_user.id,
        display_name=current_user.display_name,
        email=current_user.email,
        avatar_url=current_user.avatar_url,
        elo=current_user.elo,
        tier=current_user.tier,
        wins=current_user.wins,
        losses=current_user.losses,
        draws=current_user.draws,
        total_matches=current_user.total_matches,
        win_rate=_win_rate(current_user),
        current_streak=current_user.current_streak,
        best_streak=current_user.best_streak,
        created_at=current_user.created_at,
    )


@router.patch(
    "/me",
    response_model=ProfileResponse,
    summary="Update my profile",
    description="Update the display name and/or avatar URL of the current user.",
)
async def update_my_profile(
    body: ProfileUpdateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ProfileResponse:
    if body.display_name is not None:
        current_user.display_name = body.display_name
    if body.avatar_url is not None:
        current_user.avatar_url = body.avatar_url

    from datetime import datetime, timezone
    current_user.updated_at = datetime.now(timezone.utc)
    db.add(current_user)
    await db.commit()
    await db.refresh(current_user)

    return ProfileResponse(
        id=current_user.id,
        display_name=current_user.display_name,
        email=current_user.email,
        avatar_url=current_user.avatar_url,
        elo=current_user.elo,
        tier=current_user.tier,
        wins=current_user.wins,
        losses=current_user.losses,
        draws=current_user.draws,
        total_matches=current_user.total_matches,
        win_rate=_win_rate(current_user),
        current_streak=current_user.current_streak,
        best_streak=current_user.best_streak,
        created_at=current_user.created_at,
    )


@router.get(
    "/{user_id}",
    response_model=PublicProfileResponse,
    summary="Get public profile",
    description="View a public profile. Email and private fields are stripped.",
)
async def get_public_profile(
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PublicProfileResponse:
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    return PublicProfileResponse(
        id=user.id,
        display_name=user.display_name,
        avatar_url=user.avatar_url,
        elo=user.elo,
        tier=user.tier,
        wins=user.wins,
        losses=user.losses,
        total_matches=user.total_matches,
        win_rate=_win_rate(user),
    )
