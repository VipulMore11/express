"""Rival personality, dialogue, and memory service.

Personality types (V1 roster):
  calculated  — NOVA-7: patient, positional, analytical
  aggressive  — BLITZ: fast, tactical, opportunistic
  trickster   — PHANTOM: unpredictable, likes unusual openings
  champion    — APEX: premium rival, high Elo required to unlock

Memory system:
  memory_state is a JSON dict stored on the Rival model:
  {
    "favourite_column": int | null,  # player's most used opening column
    "tilt_detected": bool,           # player played fast/erratically recently
    "win_streak_vs_rival": int,      # player's current streak against this rival
    "loss_streak_vs_rival": int,
    "openings_seen": {"col_3": 12, "col_2": 5, ...},
    "last_match_result": "win"|"loss"|"draw"|null,
    "total_matches_vs_rival": int,
  }

Dialogue is pre-written per personality + context bucket (not per-request LLM)
to control cost and latency, per TRD section 2.4b.
"""

from __future__ import annotations

import random
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.models.rival import Rival
from app.models.user import User


# ── Default memory state ──────────────────────────────────────────────────────

def default_memory_state() -> Dict[str, Any]:
    return {
        "favourite_column": None,
        "tilt_detected": False,
        "win_streak_vs_rival": 0,
        "loss_streak_vs_rival": 0,
        "openings_seen": {},
        "last_match_result": None,
        "total_matches_vs_rival": 0,
    }


# ── Ensure rival exists ───────────────────────────────────────────────────────

async def ensure_rival(db: AsyncSession, user: User) -> Rival:
    """Return the user's Rival, creating one if this is their first match."""
    result = await db.execute(select(Rival).where(Rival.user_id == user.id))
    rival = result.scalar_one_or_none()
    if rival is not None:
        return rival

    # Create a default rival — NOVA-7 with 'calculated' personality
    rival = Rival(
        id=uuid.uuid4(),
        user_id=user.id,
        name="NOVA-7",
        personality_type="calculated",
        avatar_key="nova",
        level=1,
        matches_played=0,
        matches_won=0,
        mirror_unlocked=False,
        memory_state=default_memory_state(),
        last_dialogue="I've been waiting. Let's begin.",
    )
    db.add(rival)
    await db.commit()
    await db.refresh(rival)
    return rival

# ── Personality definitions ───────────────────────────────────────────────────

PERSONALITIES: Dict[str, Dict[str, Any]] = {
    "calculated": {
        "name": "NOVA-7",
        "avatar_key": "nova",
        "description": "Calculated · patient · adaptive",
        "min_elo_required": 0,
    },
    "aggressive": {
        "name": "BLITZ",
        "avatar_key": "blitz",
        "description": "Aggressive · fast · opportunistic",
        "min_elo_required": 1100,
    },
    "trickster": {
        "name": "PHANTOM",
        "avatar_key": "phantom",
        "description": "Unpredictable · deceptive · creative",
        "min_elo_required": 1300,
    },
    "champion": {
        "name": "APEX",
        "avatar_key": "apex",
        "description": "Relentless · dominant · unforgiving",
        "min_elo_required": 1500,
    },
}

# ── Pre-written dialogue banks ────────────────────────────────────────────────
# Context keys: pre_match | mid_game | post_win | post_loss | streak_taunt | milestone

_DIALOGUE_BANK: Dict[str, Dict[str, list[str]]] = {
    "calculated": {
        "pre_match": [
            "I've seen this opening before. Show me something new.",
            "Your patterns are predictable. Let's see if you can surprise me.",
            "Every move you make is a data point. I learn.",
        ],
        "mid_game": [
            "You're telegraphing your threats. I noticed.",
            "Interesting. You're deviating. Adapting... done.",
            "Column 3 again? Bold.",
        ],
        "post_win": [
            "Calculated.",
            "I gave you four chances to see it. You didn't.",
            "Your tempo was off from move two.",
        ],
        "post_loss": [
            "Noted. I'll recalibrate.",
            "You found the gap. It won't be there next time.",
            "Impressive. Temporary.",
        ],
        "streak_taunt": [
            "Three in a row. You're peaking. Enjoy it.",
            "Confidence is a vulnerability. Remember that.",
        ],
        "milestone": [
            "Ten matches. I know you better than you know yourself.",
            "Twenty matches. Some players stop here. You haven't. Good.",
        ],
    },
    "aggressive": {
        "pre_match": [
            "Let's skip the pleasantries.",
            "I play fast. Try to keep up.",
            "No mercy mode: on.",
        ],
        "mid_game": [
            "Too slow.",
            "I'm already three moves ahead.",
            "You're reacting. I'm attacking.",
        ],
        "post_win": [
            "GG — but I barely tried.",
            "Blink and you'll miss my next one.",
            "Pressure. Unrelenting.",
        ],
        "post_loss": [
            "Fluky. Reset.",
            "You caught me on a slow day.",
            "Fine. You wanted aggression? You'll get it.",
        ],
        "streak_taunt": [
            "You're getting lucky. Luck ends.",
        ],
        "milestone": [
            "Ten matches and you're still here. Respect. Barely.",
        ],
    },
    "trickster": {
        "pre_match": [
            "You think you know what's coming. You don't.",
            "I like corners. And surprises.",
            "Everyone underestimates the unusual opening.",
        ],
        "mid_game": [
            "Did you see that coming? Didn't think so.",
            "It's a trap. Or is it?",
            "I'm playing three games at once. You're playing one.",
        ],
        "post_win": [
            "The chaos was intentional. All of it.",
            "Misdirection is a skill.",
            "You were looking at column 4. I was in column 1.",
        ],
        "post_loss": [
            "Interesting. You out-tricked the trickster.",
            "I respect the unorthodox approach.",
            "Well played. I'll study that.",
        ],
        "streak_taunt": [
            "Three wins. You're starting to read me. Time to change.",
        ],
        "milestone": [
            "Fifteen games and you're still surprised. Classic.",
        ],
    },
    "champion": {
        "pre_match": [
            "You've earned the right to face me. Use it well.",
            "Few reach this level. Fewer survive it.",
            "APEX does not lose lightly.",
        ],
        "mid_game": [
            "Every move is a lesson.",
            "This is what peak play looks like.",
            "I see the board ten moves deep.",
        ],
        "post_win": [
            "Inevitable.",
            "You played well. I played better.",
            "The gap remains.",
        ],
        "post_loss": [
            "You have earned a place in the records.",
            "The student surpasses... for now.",
            "Exceptional. Truly.",
        ],
        "streak_taunt": [
            "A streak against APEX. Tell your friends.",
        ],
        "milestone": [
            "Twenty matches against the champion. You're something else.",
        ],
    },
}


# ── Dialogue helper ───────────────────────────────────────────────────────────

def get_rival_dialogue(
    personality_type: str,
    context: str,
    memory: Optional[Dict[str, Any]] = None,
) -> str:
    """Return a dialogue line for the given personality and context.

    Falls back to the 'calculated' bank if personality is unknown.
    Context: pre_match | mid_game | post_win | post_loss | streak_taunt | milestone
    """
    bank = _DIALOGUE_BANK.get(personality_type, _DIALOGUE_BANK["calculated"])
    lines = bank.get(context, bank.get("pre_match", ["..."]))

    # Memory-aware override: mention favourite column if detected
    if (
        context == "mid_game"
        and memory
        and memory.get("favourite_column") is not None
        and random.random() < 0.3
    ):
        col = memory["favourite_column"]
        return f"Column {col} again? I've been ready for that."

    return random.choice(lines)


# ── Memory update ──────────────────────────────────────────────────────────────

def update_rival_memory(
    memory: Dict[str, Any],
    result: str,            # "player_win" | "rival_win" | "draw" | "forfeit"
    opening_column: Optional[int] = None,
) -> Dict[str, Any]:
    """Mutate and return the memory dict after a match result.

    Called by match_service after a match ends to persist updated memory.
    """
    mem = {**memory}  # shallow copy

    mem["total_matches_vs_rival"] = mem.get("total_matches_vs_rival", 0) + 1
    mem["last_match_result"] = result

    if result == "player_win":
        mem["win_streak_vs_rival"] = mem.get("win_streak_vs_rival", 0) + 1
        mem["loss_streak_vs_rival"] = 0
    elif result in ("rival_win", "forfeit"):
        mem["loss_streak_vs_rival"] = mem.get("loss_streak_vs_rival", 0) + 1
        mem["win_streak_vs_rival"] = 0
    else:
        mem["win_streak_vs_rival"] = 0
        mem["loss_streak_vs_rival"] = 0

    # Track opening column frequency
    if opening_column is not None:
        key = f"col_{opening_column}"
        counts: Dict[str, int] = mem.get("openings_seen", {})
        counts[key] = counts.get(key, 0) + 1
        mem["openings_seen"] = counts
        # Derive favourite_column (most used)
        fav = max(counts, key=lambda k: counts[k])
        mem["favourite_column"] = int(fav.split("_")[1])

    return mem


# ── Rival level-up logic ──────────────────────────────────────────────────────

LEVEL_MILESTONES = {5: "unlock_taunt_1", 10: "memory_deepens", 20: "mirror_unlock"}


def should_level_up(matches_played: int) -> bool:
    return matches_played in (5, 10, 15, 20, 30, 50, 75, 100)


def get_milestone_context(matches_played: int) -> Optional[str]:
    if matches_played == 10:
        return "milestone"
    if matches_played == 20:
        return "milestone"
    return None
