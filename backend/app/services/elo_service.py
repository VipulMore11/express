"""Elo calculation and Elo-shadowing controller.

Standard Elo formula:
    expected = 1 / (1 + 10 ** ((opponent_elo - player_elo) / 400))
    new_elo   = player_elo + K * (actual - expected)
    actual    = 1 (win), 0.5 (draw), 0 (loss)

Elo-shadowing:
    The AI rival's effective Elo is set to player_elo * ELO_SHADOW_MULTIPLIER
    so that the AI always sits a few percent above the player, keeping matches
    in the "flow state" zone described in the PRD.

Tier mapping (used to set User.tier):
    < 1000   → Bronze
    1000–1199 → Silver
    1200–1399 → Gold
    1400–1599 → Platinum
    ≥ 1600   → Diamond
"""

from __future__ import annotations

import math
from typing import Tuple

from app.config import get_settings

settings = get_settings()

# ── Tier bands ────────────────────────────────────────────────────────────────
_TIER_BANDS = [
    (1600, "Diamond"),
    (1400, "Platinum"),
    (1200, "Gold"),
    (1000, "Silver"),
    (0,    "Bronze"),
]


def elo_to_tier(elo: int) -> str:
    """Map an Elo rating to a named tier."""
    for threshold, tier in _TIER_BANDS:
        if elo >= threshold:
            return tier
    return "Bronze"


# ── Core Elo formula ──────────────────────────────────────────────────────────

def expected_score(player_elo: int, opponent_elo: int) -> float:
    """Expected score for `player` against `opponent`."""
    return 1 / (1 + 10 ** ((opponent_elo - player_elo) / 400))


def compute_elo_delta(
    player_elo: int,
    opponent_elo: int,
    outcome: str,                       # "win" | "draw" | "loss"
    k: int | None = None,
) -> int:
    """Return the integer Elo delta for `player`.

    A positive delta means the player gained Elo; negative means lost.
    """
    k_factor = k if k is not None else settings.ELO_K_FACTOR
    actual = {"win": 1.0, "draw": 0.5, "loss": 0.0}.get(outcome, 0.0)
    exp = expected_score(player_elo, opponent_elo)
    delta = k_factor * (actual - exp)
    return round(delta)


def apply_elo_delta(current_elo: int, delta: int) -> int:
    """Apply delta, floor at 100 to prevent negative Elo."""
    return max(100, current_elo + delta)


# ── Elo-shadowing ─────────────────────────────────────────────────────────────

def shadow_elo_target(player_elo: int) -> int:
    """Return the Elo the AI rival should effectively operate at.

    Sits ELO_SHADOW_MULTIPLIER (default 1.07, i.e. ~7%) above the player,
    keeping matches close without being trivial.
    """
    return int(player_elo * settings.ELO_SHADOW_MULTIPLIER)


# ── Match outcome resolution ─────────────────────────────────────────────────

def resolve_match_outcome(
    result: str,    # "player_win" | "rival_win" | "draw" | "forfeit"
    player_elo: int,
    rival_elo_snapshot: int,
) -> Tuple[int, int]:
    """Return (player_delta, new_player_elo) for a completed match.

    'forfeit' is treated as a loss for the player.
    """
    outcome_map = {
        "player_win": "win",
        "rival_win":  "loss",
        "draw":       "draw",
        "forfeit":    "loss",
    }
    outcome = outcome_map.get(result, "loss")
    delta = compute_elo_delta(player_elo, rival_elo_snapshot, outcome)
    new_elo = apply_elo_delta(player_elo, delta)
    return delta, new_elo


# ── Streak helpers ────────────────────────────────────────────────────────────

def update_streak(current_streak: int, won: bool) -> int:
    """Update win/loss streak.

    Positive = consecutive wins, negative = consecutive losses.
    """
    if won:
        return current_streak + 1 if current_streak >= 0 else 1
    else:
        return current_streak - 1 if current_streak <= 0 else -1
