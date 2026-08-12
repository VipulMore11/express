"""Game registry — maps game ID strings to BaseGame instances.

Usage:
    from app.services.game.registry import get_game, GAME_LIST

    game = get_game("tic-tac-toe")
    state = game.create_initial_state()
"""

from __future__ import annotations

from typing import Dict, List

from app.services.game.base import BaseGame
from app.services.game.connect_four import ConnectFourGame
from app.services.game.rock_paper_scissors import RockPaperScissorsGame
from app.services.game.tic_tac_toe import TicTacToeGame

# Singleton instances
_GAMES: Dict[str, BaseGame] = {
    "connect-four": ConnectFourGame(),
    "tic-tac-toe": TicTacToeGame(),
    "rps": RockPaperScissorsGame(),
}


def get_game(game_id: str) -> BaseGame:
    """Return the BaseGame instance for the given game ID. Raises ValueError if unknown."""
    game = _GAMES.get(game_id)
    if game is None:
        valid = ", ".join(sorted(_GAMES.keys()))
        raise ValueError(f"Unknown game: '{game_id}'. Available: {valid}")
    return game


def list_games() -> List[Dict[str, str]]:
    """Return metadata for all registered games (for the /games endpoint)."""
    return [
        {
            "game_id": g.game_id,
            "display_name": g.display_name,
            "rules": g.rules_description,
        }
        for g in _GAMES.values()
    ]


# Convenience — all game IDs
GAME_IDS = list(_GAMES.keys())
GAME_LIST = list_games()
