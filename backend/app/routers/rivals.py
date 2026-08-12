"""Rivals router — /api/v1/rivals

GET   /rivals/me                  Current user's AI Rival profile
GET   /rivals/{rivalId}           Public rival profile
POST  /rivals/me/trigger-mirror   Unlock and activate Mirror Mode (requires ≥20 matches)
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.dependencies import get_current_user, get_db
from app.models.rival import Rival
from app.models.user import User
from app.services.rival_service import PERSONALITIES, get_rival_dialogue

router = APIRouter(prefix="/rivals", tags=["Rivals"])


def _rival_to_dict(rival: Rival) -> dict:
    personality_info = PERSONALITIES.get(rival.personality_type, {})
    return {
        "id": str(rival.id),
        "name": rival.name,
        "personality_type": rival.personality_type,
        "personality_description": personality_info.get("description", ""),
        "avatar_key": rival.avatar_key,
        "level": rival.level,
        "matches_played": rival.matches_played,
        "matches_won": rival.matches_won,
        "win_rate": round(rival.matches_won / rival.matches_played * 100, 1)
        if rival.matches_played > 0
        else 0.0,
        "mirror_unlocked": rival.mirror_unlocked,
        "last_dialogue": rival.last_dialogue,
        "memory_summary": _memory_summary(rival),
    }


def _memory_summary(rival: Rival) -> dict:
    """Return a player-friendly summary of the rival's memory (no raw internals)."""
    mem = rival.memory_state or {}
    return {
        "favourite_column": mem.get("favourite_column"),
        "win_streak_vs_rival": mem.get("win_streak_vs_rival", 0),
        "loss_streak_vs_rival": mem.get("loss_streak_vs_rival", 0),
        "total_matches": mem.get("total_matches_vs_rival", 0),
        "last_result": mem.get("last_match_result"),
    }


@router.get(
    "/me",
    response_model=dict,
    summary="Get my Rival",
    description="Returns the current user's AI Rival, including personality, level, memory, and a fresh dialogue line.",
)
async def get_my_rival(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    result = await db.execute(select(Rival).where(Rival.user_id == current_user.id))
    rival = result.scalar_one_or_none()

    if rival is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No rival found — start a match to meet your Rival.",
        )

    data = _rival_to_dict(rival)
    # Generate a fresh greeting
    data["fresh_dialogue"] = get_rival_dialogue(
        rival.personality_type, "pre_match", rival.memory_state
    )
    return data


@router.get(
    "/{rival_id}",
    response_model=dict,
    summary="Get public Rival profile",
)
async def get_rival(
    rival_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    result = await db.execute(select(Rival).where(Rival.id == rival_id))
    rival = result.scalar_one_or_none()
    if rival is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rival not found.")

    data = _rival_to_dict(rival)
    # Remove private memory from public view
    data.pop("memory_summary", None)
    return data


@router.post(
    "/me/trigger-mirror",
    response_model=dict,
    status_code=status.HTTP_200_OK,
    summary="Trigger Mirror Mode",
    description=(
        "Unlock Mirror Mode — the Rival will begin imitating the player's style. "
        "Requires at least 20 completed matches."
    ),
)
async def trigger_mirror_mode(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    result = await db.execute(select(Rival).where(Rival.user_id == current_user.id))
    rival = result.scalar_one_or_none()

    if rival is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No rival found.")

    if rival.matches_played < 20:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Mirror Mode requires 20 matches. You have {rival.matches_played}.",
        )

    rival.mirror_unlocked = True
    rival.personality_type = "mirror"
    db.add(rival)
    await db.commit()
    await db.refresh(rival)

    return {
        "mirror_unlocked": True,
        "message": "Mirror Mode activated. Your Rival will now imitate your play style.",
        "rival": _rival_to_dict(rival),
    }
