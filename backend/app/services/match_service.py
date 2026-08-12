"""Match service — orchestrates the full match lifecycle using the game registry + Gemini agent.

Responsibilities:
  - create_match    → initialise game state, create Rival, persist Match row
  - submit_move     → validate player move, ask Gemini for rival move, check win, update Elo
  - forfeit_match   → end match immediately as a loss
  - get_match_state → return live state from in-memory store
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.models.match import Match
from app.models.rival import Rival
from app.models.user import EloHistory, User
from app.services.elo_service import (
    elo_to_tier,
    resolve_match_outcome,
    shadow_elo_target,
    update_streak,
)
from app.services.game.gemini_agent import get_ai_move
from app.services.game.registry import get_game
from app.services.rival_service import (
    default_memory_state,
    ensure_rival,
    get_rival_dialogue,
    update_rival_memory,
)


# ── In-memory match state store ───────────────────────────────────────────────

class _InMemoryStateStore:
    """Simple dict-backed store. Swap to aioredis for production."""

    def __init__(self) -> None:
        self._data: Dict[str, Dict[str, Any]] = {}

    def get(self, match_id: str) -> Optional[Dict[str, Any]]:
        return self._data.get(match_id)

    def put(self, match_id: str, state: Dict[str, Any]) -> None:
        self._data[match_id] = state

    def delete(self, match_id: str) -> None:
        self._data.pop(match_id, None)


_store: Optional[_InMemoryStateStore] = None


def _get_store() -> _InMemoryStateStore:
    global _store
    if _store is None:
        _store = _InMemoryStateStore()
    return _store


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ── Create match ──────────────────────────────────────────────────────────────

async def create_match(
    db: AsyncSession,
    user: User,
    game: str = "connect-four",
) -> Dict[str, Any]:
    """Create a new match and return the initial state."""

    # Validate game type
    game_instance = get_game(game)

    # Ensure rival exists
    rival = await ensure_rival(db, user)

    # Create initial game state
    game_state = game_instance.create_initial_state()

    match_id = str(uuid.uuid4())
    started_at = _utcnow()

    # Persist Match row
    match_obj = Match(
        id=uuid.UUID(match_id),
        user_id=user.id,
        rival_id=rival.id,
        game=game,
        status="active",
        started_at=started_at,
    )
    db.add(match_obj)
    await db.commit()

    # Rival greeting
    rival_dialogue = get_rival_dialogue(
        rival.personality_type, "pre_match", rival.memory_state
    )

    # Build the live state
    state: Dict[str, Any] = {
        "match_id": match_id,
        "game": game,
        "status": "active",
        "result": None,
        "turn": "player",
        "game_state": game_state,
        "board": game_state.get("board", []),  # backwards compat for board games
        "move_count": 0,
        "move_log": [],
        "message": f"Match started — {game_instance.display_name}",
        "rival_dialogue": rival_dialogue,
        "rival_id": str(rival.id),
        "rival_name": rival.name,
        "rival_personality": rival.personality_type,
        "rival_level": rival.level,
        "player_elo": user.elo,
        "rival_elo_snapshot": shadow_elo_target(user.elo),
        "elo_delta": None,
    }

    _get_store().put(match_id, state)
    return state


# ── Submit move ───────────────────────────────────────────────────────────────

async def submit_move(
    db: AsyncSession,
    match_id: str,
    user: User,
    move_data: Dict[str, Any],
) -> Dict[str, Any]:
    """Validate player move, ask Gemini for rival move, check win, return new state."""

    store = _get_store()
    state = store.get(match_id)
    if state is None:
        raise ValueError(f"Match {match_id} not found.")
    if state["status"] != "active":
        raise ValueError("Match is already ended.")
    if state["turn"] != "player":
        raise ValueError("It's not your turn.")

    game_id = state["game"]
    game = get_game(game_id)
    game_state = state["game_state"]
    move_count = state["move_count"]

    # ── Validate player move ──────────────────────────────────────────────
    error = game.validate_move(game_state, move_data, "player")
    if error:
        raise ValueError(f"Invalid move: {error}")

    # ── Apply player move ─────────────────────────────────────────────────
    game_state = game.apply_move(game_state, move_data, "player")

    player_move_entry: Dict[str, Any] = {
        "seq": move_count,
        "actor": "player",
        "move_data": move_data,
        "ts": _utcnow().isoformat(),
    }
    state["move_log"].append(player_move_entry)
    move_count += 1

    # ── Check player win ──────────────────────────────────────────────────
    winner = game.check_winner(game_state)
    if winner == "player":
        state["game_state"] = game_state
        state["board"] = game_state.get("board", state.get("board", []))
        return await _end_match(db, match_id, state, game_state, "player_win", move_count,
                                player_move_entry=player_move_entry, rival_move_entry=None)
    if winner == "draw":
        state["game_state"] = game_state
        state["board"] = game_state.get("board", state.get("board", []))
        return await _end_match(db, match_id, state, game_state, "draw", move_count,
                                player_move_entry=player_move_entry, rival_move_entry=None)

    # ── AI move via Gemini ────────────────────────────────────────────────
    state["turn"] = "rival"

    ai_move_data = await get_ai_move(
        game=game,
        state=game_state,
        rival_personality=state.get("rival_personality", "calculated"),
        rival_name=state.get("rival_name", "NOVA-7"),
        move_history=state["move_log"],
    )

    # Validate AI move (Gemini can occasionally hallucinate)
    ai_error = game.validate_move(game_state, ai_move_data, "rival")
    if ai_error:
        # Fallback to random valid move
        import random
        valid_moves = game.get_valid_moves(game_state, "rival")
        ai_move_data = random.choice(valid_moves) if valid_moves else ai_move_data

    # Apply AI move
    game_state = game.apply_move(game_state, ai_move_data, "rival")

    rival_move_entry: Dict[str, Any] = {
        "seq": move_count,
        "actor": "rival",
        "move_data": ai_move_data,
        "ts": _utcnow().isoformat(),
    }
    state["move_log"].append(rival_move_entry)
    move_count += 1

    # ── Check rival win / draw after AI move ──────────────────────────────
    winner = game.check_winner(game_state)
    if winner == "rival":
        state["game_state"] = game_state
        state["board"] = game_state.get("board", state.get("board", []))
        return await _end_match(db, match_id, state, game_state, "rival_win", move_count,
                                player_move_entry=player_move_entry, rival_move_entry=rival_move_entry)
    if winner == "draw":
        state["game_state"] = game_state
        state["board"] = game_state.get("board", state.get("board", []))
        return await _end_match(db, match_id, state, game_state, "draw", move_count,
                                player_move_entry=player_move_entry, rival_move_entry=rival_move_entry)

    # ── Game continues ────────────────────────────────────────────────────
    state["game_state"] = game_state
    state["board"] = game_state.get("board", state.get("board", []))
    state["move_count"] = move_count
    state["turn"] = "player"

    rival_dialogue = get_rival_dialogue(
        state.get("rival_personality", "calculated"),
        "during_match",
        None,
    )

    store.put(match_id, state)

    return {
        "match_id": match_id,
        "game": game_id,
        "status": "active",
        "result": None,
        "board": state["board"],
        "game_state": game_state,
        "turn": "player",
        "move_count": move_count,
        "message": "Your move.",
        "rival_dialogue": rival_dialogue,
        "player_move": player_move_entry.get("move_data"),
        "rival_move": rival_move_entry.get("move_data"),
        "elo_delta": None,
    }


# ── Forfeit ───────────────────────────────────────────────────────────────────

async def forfeit_match(
    db: AsyncSession,
    match_id: str,
    user: User,
) -> Dict[str, Any]:
    """End a match as a forfeit (player loses Elo)."""
    store = _get_store()
    state = store.get(match_id)
    if state is None:
        raise ValueError(f"Match {match_id} not found.")
    if state["status"] != "active":
        raise ValueError("Match is already ended.")

    game_state = state["game_state"]
    move_count = state["move_count"]
    return await _end_match(db, match_id, state, game_state, "forfeit", move_count,
                            player_move_entry=None, rival_move_entry=None)


async def get_match_state(match_id: str, user: User) -> Optional[Dict[str, Any]]:
    """Return live match state from store, or None if not found."""
    return _get_store().get(match_id)


# ── Internal: end a match ─────────────────────────────────────────────────────

async def _end_match(
    db: AsyncSession,
    match_id: str,
    state: Dict[str, Any],
    game_state: Dict[str, Any],
    result: str,
    move_count: int,
    player_move_entry: Optional[Dict[str, Any]],
    rival_move_entry: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """Persist match end, update Elo, update rival memory."""

    ended_at = _utcnow()
    state["status"] = "completed"
    state["result"] = result
    state["game_state"] = game_state
    state["board"] = game_state.get("board", state.get("board", []))
    state["move_count"] = move_count
    state["turn"] = "ended"

    # ── Elo update ────────────────────────────────────────────────────────
    player_elo_before = state["player_elo"]
    rival_elo_snapshot = state["rival_elo_snapshot"]
    elo_delta, new_elo = resolve_match_outcome(result, player_elo_before, rival_elo_snapshot)
    state["elo_delta"] = elo_delta

    # Persist to DB
    match_uuid = uuid.UUID(match_id)
    match_result = await db.execute(select(Match).where(Match.id == match_uuid))
    match_obj = match_result.scalar_one_or_none()

    if match_obj:
        match_obj.status = "completed"
        match_obj.result = result
        match_obj.ended_at = ended_at
        match_obj.move_log = state["move_log"]
        match_obj.final_board = state["board"]
        match_obj.elo_delta = elo_delta
        # Handle timezone-naive started_at from SQLite
        started = match_obj.started_at
        if started.tzinfo is None:
            started = started.replace(tzinfo=timezone.utc)
        match_obj.duration_seconds = int((ended_at - started).total_seconds())
        db.add(match_obj)

    # Update user stats
    user_obj = None
    if match_obj:
        user_result = await db.execute(
            select(User).where(User.id == match_obj.user_id)
        )
        user_obj = user_result.scalar_one_or_none()
    if user_obj and match_obj:
        won = result == "player_win"
        drew = result == "draw"
        user_obj.elo = new_elo
        user_obj.tier = elo_to_tier(new_elo)
        user_obj.total_matches += 1
        if won:
            user_obj.wins += 1
        elif drew:
            user_obj.draws += 1
        else:
            user_obj.losses += 1
        user_obj.current_streak = update_streak(user_obj.current_streak, won)
        user_obj.best_streak = max(user_obj.best_streak, user_obj.current_streak)
        user_obj.updated_at = ended_at
        db.add(user_obj)

        # Elo history entry
        elo_entry = EloHistory(
            user_id=user_obj.id,
            match_id=match_obj.id,
            elo_before=player_elo_before,
            elo_after=new_elo,
            delta=elo_delta,
            recorded_at=ended_at,
        )
        db.add(elo_entry)

    # Update rival memory + level
    rival_result = await db.execute(select(Rival).where(Rival.id == uuid.UUID(state["rival_id"])))
    rival_obj = rival_result.scalar_one_or_none()
    if rival_obj:
        opening_move_data = None
        if state["move_log"]:
            first_player_move = next((m for m in state["move_log"] if m["actor"] == "player"), None)
            if first_player_move:
                opening_move_data = first_player_move.get("move_data", {})

        # For Connect Four, get opening column; for others, use None
        opening_col = opening_move_data.get("column") if opening_move_data else None

        memory = rival_obj.memory_state or default_memory_state()
        rival_obj.memory_state = update_rival_memory(memory, result, opening_col)
        rival_obj.matches_played += 1
        if result == "rival_win":
            rival_obj.matches_won += 1
        # Level up every 5 matches
        rival_obj.level = 1 + rival_obj.matches_played // 5

        # Post-match dialogue
        rival_obj.last_dialogue = get_rival_dialogue(
            rival_obj.personality_type,
            "post_win" if result == "rival_win" else "post_loss" if result == "player_win" else "post_draw",
            rival_obj.memory_state,
        )
        db.add(rival_obj)

    await db.commit()

    # Update in-memory state
    store = _get_store()
    state["player_elo"] = new_elo
    store.put(match_id, state)

    # Result message
    result_map = {
        "player_win": "You win! 🎉",
        "rival_win": f"{state.get('rival_name', 'NOVA-7')} wins.",
        "draw": "It's a draw.",
        "forfeit": "You forfeited.",
    }

    return {
        "match_id": match_id,
        "game": state["game"],
        "status": "completed",
        "result": result,
        "board": state["board"],
        "game_state": game_state,
        "turn": "ended",
        "move_count": move_count,
        "message": result_map.get(result, "Match ended."),
        "rival_dialogue": rival_obj.last_dialogue if rival_obj else None,
        "player_move": player_move_entry.get("move_data") if player_move_entry else None,
        "rival_move": rival_move_entry.get("move_data") if rival_move_entry else None,
        "elo_delta": elo_delta,
    }
