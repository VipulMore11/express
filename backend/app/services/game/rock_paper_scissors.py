"""Rock-Paper-Scissors — best of N rounds.

State format:
{
    "best_of": 5,
    "rounds": [
        {"player_choice": "rock", "rival_choice": "scissors", "winner": "player"},
        ...
    ],
    "player_score": 1,
    "rival_score": 0
}

Move format:  {"choice": "rock"}  (one of: rock, paper, scissors)

Key design: The rival's choice is made BEFORE seeing the player's current choice
(prompt only includes history of previous rounds for pattern detection).
"""

from __future__ import annotations

import copy
from typing import Any, Dict, List, Optional

from app.services.game.base import BaseGame

VALID_CHOICES = {"rock", "paper", "scissors"}
BEATS = {"rock": "scissors", "paper": "rock", "scissors": "paper"}


def _determine_round_winner(player_choice: str, rival_choice: str) -> Optional[str]:
    """Return 'player', 'rival', or None (draw) for a single round."""
    if player_choice == rival_choice:
        return None
    if BEATS.get(player_choice) == rival_choice:
        return "player"
    return "rival"


class RockPaperScissorsGame(BaseGame):

    @property
    def game_id(self) -> str:
        return "rps"

    @property
    def display_name(self) -> str:
        return "Rock Paper Scissors"

    @property
    def rules_description(self) -> str:
        return (
            "Rock Paper Scissors — best of 5 rounds. "
            "Rock beats Scissors, Scissors beats Paper, Paper beats Rock. "
            "Tied rounds don't count toward the score. "
            "First to 3 round wins takes the match. "
            "IMPORTANT: You must choose your move based ONLY on the history of previous rounds. "
            "You do NOT know the player's choice for the current round — you are choosing simultaneously. "
            "You should try to detect patterns in the player's choices and exploit them."
        )

    @property
    def move_format_hint(self) -> str:
        return '{"choice": "rock"} or {"choice": "paper"} or {"choice": "scissors"}'

    def create_initial_state(self) -> Dict[str, Any]:
        return {
            "best_of": 5,
            "rounds": [],
            "player_score": 0,
            "rival_score": 0,
        }

    def validate_move(self, state: Dict[str, Any], move_data: Dict[str, Any], actor: str) -> Optional[str]:
        choice = move_data.get("choice", "").lower().strip()
        if choice not in VALID_CHOICES:
            return f"Choice must be one of: {', '.join(sorted(VALID_CHOICES))}. Got: '{choice}'."
        return None

    def apply_move(self, state: Dict[str, Any], move_data: Dict[str, Any], actor: str) -> Dict[str, Any]:
        """For RPS, apply_move is called twice per round (once for each actor).

        The match service should call this as:
        1. Apply player move (stores pending_player_choice)
        2. Apply rival move (stores pending_rival_choice + resolves round)
        """
        new_state = copy.deepcopy(state)
        choice = move_data["choice"].lower().strip()

        if actor == "player":
            new_state["pending_player_choice"] = choice
        elif actor == "rival":
            player_choice = new_state.get("pending_player_choice")
            if player_choice is None:
                # Shouldn't happen, but handle gracefully
                new_state["pending_rival_choice"] = choice
                return new_state

            rival_choice = choice
            round_winner = _determine_round_winner(player_choice, rival_choice)

            round_entry = {
                "player_choice": player_choice,
                "rival_choice": rival_choice,
                "winner": round_winner,
                "round_number": len(new_state["rounds"]) + 1,
            }
            new_state["rounds"].append(round_entry)

            if round_winner == "player":
                new_state["player_score"] = new_state.get("player_score", 0) + 1
            elif round_winner == "rival":
                new_state["rival_score"] = new_state.get("rival_score", 0) + 1

            # Clear pending
            new_state.pop("pending_player_choice", None)
            new_state.pop("pending_rival_choice", None)

        return new_state

    def check_winner(self, state: Dict[str, Any]) -> Optional[str]:
        wins_needed = (state.get("best_of", 5) // 2) + 1  # e.g., 3 for best-of-5
        p_score = state.get("player_score", 0)
        r_score = state.get("rival_score", 0)

        if p_score >= wins_needed:
            return "player"
        if r_score >= wins_needed:
            return "rival"

        # Also end if all rounds are played
        total_rounds = len(state.get("rounds", []))
        if total_rounds >= state.get("best_of", 5):
            if p_score > r_score:
                return "player"
            elif r_score > p_score:
                return "rival"
            return "draw"

        return None

    def is_game_over(self, state: Dict[str, Any]) -> bool:
        return self.check_winner(state) is not None

    def format_for_llm(self, state: Dict[str, Any], actor: str) -> str:
        rounds = state.get("rounds", [])
        p_score = state.get("player_score", 0)
        r_score = state.get("rival_score", 0)

        if not rounds:
            return (
                "This is the first round — no history yet. "
                "Pick rock, paper, or scissors. "
                "Try to be unpredictable."
            )

        history_lines = []
        for rnd in rounds:
            winner_label = (
                "you won" if rnd["winner"] == "rival"
                else "player won" if rnd["winner"] == "player"
                else "draw"
            )
            history_lines.append(
                f"  Round {rnd['round_number']}: Player chose {rnd['player_choice']}, "
                f"You chose {rnd['rival_choice']} → {winner_label}"
            )
        history_str = "\n".join(history_lines)

        return (
            f"Previous rounds:\n{history_str}\n\n"
            f"Score: Player {p_score} – You {r_score} (first to {(state.get('best_of', 5) // 2) + 1})\n\n"
            f"Analyze the player's pattern and choose your move for the next round. "
            f"Remember: you cannot see what the player chose this round."
        )

    def get_valid_moves(self, state: Dict[str, Any], actor: str) -> List[Dict[str, Any]]:
        return [{"choice": c} for c in sorted(VALID_CHOICES)]

    def format_board_visual(self, state: Dict[str, Any]) -> Optional[str]:
        rounds = state.get("rounds", [])
        if not rounds:
            return "No rounds played yet."
        lines = []
        for rnd in rounds:
            emoji = {"rock": "🪨", "paper": "📄", "scissors": "✂️"}
            p = emoji.get(rnd["player_choice"], rnd["player_choice"])
            r = emoji.get(rnd["rival_choice"], rnd["rival_choice"])
            result = "Draw" if rnd["winner"] is None else f"{rnd['winner']} wins"
            lines.append(f"R{rnd['round_number']}: {p} vs {r} → {result}")
        return "\n".join(lines)
