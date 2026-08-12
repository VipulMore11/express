"""AI difficulty adapter — wraps the Connect Four engine.

Responsibility:
  Given the player's current Elo and the Rival's level, choose an appropriate
  minimax search depth and optionally inject random suboptimal moves to produce
  a difficulty that keeps matches close (the "flow state" zone described in the PRD).

Elo-shadowing:
  The AI targets an Elo roughly player_elo * ELO_SHADOW_MULTIPLIER (default 1.07).
  Depth is mapped from that target Elo via the ELO_DEPTH_TABLE below.

Randomness injection:
  At low depths, there is a probability (RANDOM_MOVE_PROB) that the engine
  plays a random valid move instead of the minimax best move.  This adds
  personality jitter and makes the AI feel less mechanical.
"""

from __future__ import annotations

import random
from typing import Dict, Optional, Tuple

from app.config import get_settings
from app.services.game.connect_four import Board, minimax_best_move

settings = get_settings()

# ── Elo → depth mapping ───────────────────────────────────────────────────────
# Each entry: (min_elo, max_elo_exclusive) → (depth, random_move_prob)
# depth=1 is near-random; depth=7 is near-perfect for Connect Four.
_ELO_DEPTH_TABLE: list[Tuple[int, int, int, float]] = [
    (0,    800,   1, 0.40),   # Very easy — lots of random moves
    (800,  1000,  2, 0.25),   # Easy
    (1000, 1100,  3, 0.15),   # Medium-easy
    (1100, 1200,  4, 0.10),   # Medium
    (1200, 1350,  5, 0.05),   # Medium-hard
    (1350, 1500,  6, 0.02),   # Hard
    (1500, 9999,  7, 0.00),   # Expert (no randomness)
]


def _depth_for_elo(elo: int) -> Tuple[int, float]:
    """Return (depth, random_move_prob) for a given target Elo."""
    for lo, hi, depth, prob in _ELO_DEPTH_TABLE:
        if lo <= elo < hi:
            # Clamp depth to configured ceiling
            depth = min(depth, settings.CONNECT_FOUR_MAX_DEPTH)
            return depth, prob
    return settings.CONNECT_FOUR_MAX_DEPTH, 0.0


def get_ai_move(
    board: Board,
    player_elo: int,
    rival_level: int = 1,
) -> Dict[str, int]:
    """Compute the AI's next move using Elo-shadowing difficulty.

    Args:
        board:        Current board state.
        player_elo:   Player's current Elo rating.
        rival_level:  Rival's progression level (1–10); slightly adjusts target.

    Returns:
        {"column": int, "row": int}
    """
    valid = board.valid_moves()
    if not valid:
        raise ValueError("No valid moves — board is full.")

    # Elo-shadow: target slightly above player Elo, boosted by rival level
    level_bonus = rival_level * 20  # each rival level adds ~20 Elo equivalent
    target_elo = int(player_elo * settings.ELO_SHADOW_MULTIPLIER) + level_bonus
    depth, random_prob = _depth_for_elo(target_elo)

    # Random move injection (personality jitter)
    if random_prob > 0 and random.random() < random_prob:
        col = random.choice(valid)
    else:
        col = minimax_best_move(board, depth=depth)

    row = board.drop_row(col)
    return {"column": col, "row": row}


def get_ai_move_sync(
    board_grid: list,
    player_elo: int,
    rival_level: int = 1,
) -> Dict[str, int]:
    """Convenience wrapper that accepts a raw 2D list (from JSON storage)."""
    board = Board.from_list(board_grid)
    return get_ai_move(board, player_elo=player_elo, rival_level=rival_level)
