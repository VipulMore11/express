"""Auth router — /api/v1/auth

POST /auth/verify   Verify a Firebase ID token; returns user info (creates on first login).
POST /auth/register Explicit user registration (optional, used for profile setup).
GET  /auth/me       Convenience alias for the current authenticated user.
"""

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_current_user, get_db
from app.models.user import User
from app.schemas.auth import UserCreateRequest, UserResponse

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post(
    "/verify",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    summary="Verify token and return user",
    description=(
        "Verify the Firebase ID token in the Authorization header. "
        "If the user does not yet exist in the database, a new record is created automatically. "
        "In development (FIREBASE_PROJECT_ID unset), any Bearer value is accepted as the user ID."
    ),
)
async def verify_and_get_user(
    current_user: User = Depends(get_current_user),
) -> UserResponse:
    """Verify the bearer token and return the user profile."""
    return UserResponse(
        id=current_user.id,
        auth_id=current_user.auth_id,
        display_name=current_user.display_name,
        email=current_user.email,
        avatar_url=current_user.avatar_url,
        elo=current_user.elo,
        tier=current_user.tier,
        wins=current_user.wins,
        losses=current_user.losses,
        total_matches=current_user.total_matches,
        current_streak=current_user.current_streak,
    )


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Get current user",
)
async def get_me(
    current_user: User = Depends(get_current_user),
) -> UserResponse:
    """Alias for /verify — returns the authenticated user's record."""
    return UserResponse(
        id=current_user.id,
        auth_id=current_user.auth_id,
        display_name=current_user.display_name,
        email=current_user.email,
        avatar_url=current_user.avatar_url,
        elo=current_user.elo,
        tier=current_user.tier,
        wins=current_user.wins,
        losses=current_user.losses,
        total_matches=current_user.total_matches,
        current_streak=current_user.current_streak,
    )
