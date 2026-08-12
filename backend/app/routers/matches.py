"""Matches router — /api/v1/matches

POST   /matches                     Start a new match (any game type)
GET    /matches                     Paginated match history
GET    /matches/{matchId}           Get match state
POST   /matches/{matchId}/moves     Submit a player move (Gemini AI responds)
POST   /matches/{matchId}/forfeit   Forfeit the active match
"""

import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import func, select

from app.dependencies import get_current_user, get_db
from app.models.match import Match
from app.models.rival import Rival
from app.models.user import User
from app.schemas.match import (
    MatchCreateRequest,
    MatchListResponse,
    MoveRequest,
    MatchSummary,
)
from app.services import coach_service, match_service
from app.services.game.registry import list_games

router = APIRouter(prefix="/matches", tags=["Matches"])


# ── GET /games — list available games ─────────────────────────────────────────

@router.get(
    "/games",
    response_model=list,
    summary="List available games",
    description="Returns metadata for all registered game types.",
)
async def get_games() -> list:
    return list_games()


# ── POST /matches ─────────────────────────────────────────────────────────────

@router.post(
    "",
    response_model=dict,
    status_code=status.HTTP_201_CREATED,
    summary="Start a new match",
    description="Creates a new match for any supported game type. Returns initial state.",
)
async def create_match(
    body: MatchCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    try:
        state = await match_service.create_match(db, current_user, game=body.game)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return state


# ── GET /matches ──────────────────────────────────────────────────────────────

@router.get(
    "",
    response_model=MatchListResponse,
    summary="Match history",
    description="Paginated list of matches for the authenticated user.",
)
async def list_matches(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MatchListResponse:
    offset = (page - 1) * page_size

    count_result = await db.execute(
        select(func.count()).select_from(Match).where(Match.user_id == current_user.id)
    )
    total = count_result.scalar_one()

    matches_result = await db.execute(
        select(Match)
        .where(Match.user_id == current_user.id)
        .order_by(Match.started_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    matches = matches_result.scalars().all()

    rival_ids = list({m.rival_id for m in matches})
    rivals_result = await db.execute(select(Rival).where(Rival.id.in_(rival_ids))) if rival_ids else None
    rival_map = {r.id: r.name for r in rivals_result.scalars().all()} if rivals_result else {}

    items = [
        MatchSummary(
            match_id=m.id,
            game=m.game,
            status=m.status,
            result=m.result,
            rival_name=rival_map.get(m.rival_id, "Unknown"),
            move_count=len(m.move_log or []),
            duration_seconds=m.duration_seconds,
            elo_delta=m.elo_delta,
            started_at=m.started_at,
            ended_at=m.ended_at,
        )
        for m in matches
    ]

    return MatchListResponse(items=items, total=total, page=page, page_size=page_size)


# ── GET /matches/{matchId} ────────────────────────────────────────────────────

@router.get(
    "/{match_id}",
    response_model=dict,
    summary="Get match state",
)
async def get_match(
    match_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    state = await match_service.get_match_state(str(match_id), current_user)
    if state is not None:
        return state

    result = await db.execute(select(Match).where(Match.id == match_id))
    match_obj = result.scalar_one_or_none()
    if match_obj is None or match_obj.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found.")

    rival_result = await db.execute(select(Rival).where(Rival.id == match_obj.rival_id))
    rival_obj = rival_result.scalar_one_or_none()

    return {
        "match_id": str(match_obj.id),
        "game": match_obj.game,
        "status": match_obj.status,
        "result": match_obj.result,
        "board": match_obj.final_board or [],
        "game_state": match_obj.final_board or {},
        "move_count": len(match_obj.move_log or []),
        "move_log": match_obj.move_log or [],
        "elo_delta": match_obj.elo_delta,
        "started_at": match_obj.started_at.isoformat(),
        "ended_at": match_obj.ended_at.isoformat() if match_obj.ended_at else None,
        "rival_name": rival_obj.name if rival_obj else "Unknown",
    }


# ── POST /matches/{matchId}/moves ─────────────────────────────────────────────

@router.post(
    "/{match_id}/moves",
    response_model=dict,
    status_code=status.HTTP_200_OK,
    summary="Submit a player move",
    description=(
        "Submit the player's move. The backend validates it, calls the Gemini AI agent "
        "for the rival's response, and returns the new game state."
    ),
)
async def submit_move(
    match_id: uuid.UUID,
    body: MoveRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    try:
        state = await match_service.submit_move(db, str(match_id), current_user, body.move_data)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    # If match just ended, trigger async coach summary
    if state.get("status") == "completed":
        match_result = await db.execute(select(Match).where(Match.id == match_id))
        match_obj = match_result.scalar_one_or_none()
        if match_obj:
            rival_result = await db.execute(select(Rival).where(Rival.id == match_obj.rival_id))
            rival_obj = rival_result.scalar_one_or_none()
            background_tasks.add_task(
                coach_service.generate_coach_summary,
                db=db,
                match_id=match_id,
                move_log=match_obj.move_log or [],
                result=match_obj.result or "rival_win",
                rival_name=rival_obj.name if rival_obj else "NOVA-7",
                rival_personality=rival_obj.personality_type if rival_obj else "calculated",
            )

    return state


# ── POST /matches/{matchId}/forfeit ──────────────────────────────────────────

@router.post(
    "/{match_id}/forfeit",
    response_model=dict,
    status_code=status.HTTP_200_OK,
    summary="Forfeit the active match",
)
async def forfeit_match(
    match_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    try:
        state = await match_service.forfeit_match(db, str(match_id), current_user)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    match_result = await db.execute(select(Match).where(Match.id == match_id))
    match_obj = match_result.scalar_one_or_none()
    if match_obj:
        rival_result = await db.execute(select(Rival).where(Rival.id == match_obj.rival_id))
        rival_obj = rival_result.scalar_one_or_none()
        background_tasks.add_task(
            coach_service.generate_coach_summary,
            db=db,
            match_id=match_id,
            move_log=match_obj.move_log or [],
            result="forfeit",
            rival_name=rival_obj.name if rival_obj else "NOVA-7",
            rival_personality=rival_obj.personality_type if rival_obj else "calculated",
        )

    return state
