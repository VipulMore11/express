"""Abstract base class for all game types.

Every game in the Rival roster implements this interface.
The game handles state management, validation, and win detection.
The AI move decision is delegated to the Gemini agent (gemini_agent.py).
"""

from __future__ import annotations

import abc
from typing import Any, Dict, List, Optional, Tuple


class BaseGame(abc.ABC):
    """Abstract game interface that all Rival games implement."""

    @property
    @abc.abstractmethod
    def game_id(self) -> str:
        """Unique identifier string, e.g. 'connect-four', 'tic-tac-toe', 'rps'."""
        ...

    @property
    @abc.abstractmethod
    def display_name(self) -> str:
        """Human-readable name shown in the UI."""
        ...

    @property
    @abc.abstractmethod
    def rules_description(self) -> str:
        """Short rules text fed into the LLM prompt so Gemini knows how to play."""
        ...

    @property
    @abc.abstractmethod
    def move_format_hint(self) -> str:
        """JSON format hint for the LLM, e.g. '{"column": 3}' or '{"choice": "rock"}'."""
        ...

    @abc.abstractmethod
    def create_initial_state(self) -> Dict[str, Any]:
        """Return the starting game state as a JSON-serialisable dict."""
        ...

    @abc.abstractmethod
    def validate_move(self, state: Dict[str, Any], move_data: Dict[str, Any], actor: str) -> Optional[str]:
        """Validate a move. Return None if valid, or an error message string if invalid."""
        ...

    @abc.abstractmethod
    def apply_move(self, state: Dict[str, Any], move_data: Dict[str, Any], actor: str) -> Dict[str, Any]:
        """Apply a validated move and return the new state. Does NOT mutate the input."""
        ...

    @abc.abstractmethod
    def check_winner(self, state: Dict[str, Any]) -> Optional[str]:
        """Return 'player', 'rival', 'draw', or None (game still in progress)."""
        ...

    @abc.abstractmethod
    def is_game_over(self, state: Dict[str, Any]) -> bool:
        """Return True if the game is over (someone won or draw)."""
        ...

    @abc.abstractmethod
    def format_for_llm(self, state: Dict[str, Any], actor: str) -> str:
        """Format the current state as a human-readable string for the LLM prompt."""
        ...

    @abc.abstractmethod
    def get_valid_moves(self, state: Dict[str, Any], actor: str) -> List[Dict[str, Any]]:
        """Return a list of all valid moves for the given actor. Used for fallback/validation."""
        ...

    def format_board_visual(self, state: Dict[str, Any]) -> Optional[str]:
        """Return an ASCII representation of the board (for board-based games). Optional."""
        return None
