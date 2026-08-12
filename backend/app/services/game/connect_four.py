"""Connect Four game — 6×7 grid, first to 4 in a row.

Refactored to implement BaseGame. The Board class is kept for internal logic.
Minimax is removed — AI moves are now handled by the Gemini agent.

State format:
{
    "board": [
        [null, null, null, null, null, null, null],
        ... (6 rows)
    ]
}

Move format:  {"column": 3}  (0–6)
"""

from __future__ import annotations

import copy
from typing import Any, Dict, List, Optional, Tuple

from app.services.game.base import BaseGame

ROWS = 6
COLS = 7
WIN_LENGTH = 4


class Board:
    """Immutable-style Connect Four board. drop() returns a new Board."""

    __slots__ = ("_grid",)

    def __init__(self, grid: Optional[List[List[Optional[str]]]] = None):
        if grid is None:
            self._grid: List[List[Optional[str]]] = [
                [None] * COLS for _ in range(ROWS)
            ]
        else:
            self._grid = [row[:] for row in grid]

    def drop(self, col: int, actor: str) -> "Board":
        if col < 0 or col >= COLS:
            raise ValueError(f"Column {col} out of range (0–{COLS - 1}).")
        row = self.drop_row(col)
        if row is None:
            raise ValueError(f"Column {col} is full.")
        new_grid = [r[:] for r in self._grid]
        new_grid[row][col] = actor
        return Board(new_grid)

    def drop_row(self, col: int) -> Optional[int]:
        for r in range(ROWS - 1, -1, -1):
            if self._grid[r][col] is None:
                return r
        return None

    def valid_moves(self) -> List[int]:
        return [c for c in range(COLS) if self._grid[0][c] is None]

    def is_full(self) -> bool:
        return all(self._grid[0][c] is not None for c in range(COLS))

    def check_win(self, actor: str) -> bool:
        g = self._grid
        for r in range(ROWS):
            for c in range(COLS):
                for dr, dc in [(0, 1), (1, 0), (1, 1), (1, -1)]:
                    if all(
                        0 <= r + dr * i < ROWS
                        and 0 <= c + dc * i < COLS
                        and g[r + dr * i][c + dc * i] == actor
                        for i in range(WIN_LENGTH)
                    ):
                        return True
        return False

    def to_list(self) -> List[List[Optional[str]]]:
        return [row[:] for row in self._grid]

    @classmethod
    def from_list(cls, grid: List[List[Optional[str]]]) -> "Board":
        return cls(grid)


class ConnectFourGame(BaseGame):

    @property
    def game_id(self) -> str:
        return "connect-four"

    @property
    def display_name(self) -> str:
        return "Connect Four"

    @property
    def rules_description(self) -> str:
        return (
            "Connect Four is played on a 6-row by 7-column vertical grid. "
            "Players take turns dropping discs into columns — the disc falls to the lowest available row. "
            "The first player to connect 4 discs in a row (horizontally, vertically, or diagonally) wins. "
            "If the board is completely filled with no winner, the game is a draw. "
            "The human is 'player' (X) and you are 'rival' (O). "
            "Column indices are 0–6 (left to right)."
        )

    @property
    def move_format_hint(self) -> str:
        return '{"column": <0-6>}'

    def create_initial_state(self) -> Dict[str, Any]:
        return {
            "board": [[None] * COLS for _ in range(ROWS)],
        }

    def validate_move(self, state: Dict[str, Any], move_data: Dict[str, Any], actor: str) -> Optional[str]:
        col = move_data.get("column")
        if col is None:
            return "Move must include 'column'."
        if not isinstance(col, int) or col < 0 or col >= COLS:
            return f"Column must be an integer 0–{COLS - 1}."
        board = Board.from_list(state["board"])
        if board.drop_row(col) is None:
            return f"Column {col} is full."
        return None

    def apply_move(self, state: Dict[str, Any], move_data: Dict[str, Any], actor: str) -> Dict[str, Any]:
        board = Board.from_list(state["board"])
        new_board = board.drop(move_data["column"], actor)
        return {"board": new_board.to_list()}

    def check_winner(self, state: Dict[str, Any]) -> Optional[str]:
        board = Board.from_list(state["board"])
        if board.check_win("player"):
            return "player"
        if board.check_win("rival"):
            return "rival"
        if board.is_full():
            return "draw"
        return None

    def is_game_over(self, state: Dict[str, Any]) -> bool:
        return self.check_winner(state) is not None

    def format_for_llm(self, state: Dict[str, Any], actor: str) -> str:
        board = state["board"]
        rows_str = []
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                cell = board[r][c]
                if cell == "player":
                    cells.append("X")
                elif cell == "rival":
                    cells.append("O")
                else:
                    cells.append(".")
            rows_str.append(" ".join(cells))
        board_str = "\n".join(rows_str)
        col_labels = " ".join(str(c) for c in range(COLS))

        valid_cols = [c for c in range(COLS) if board[0][c] is None]

        return (
            f"Current board (X = player, O = you/rival, . = empty):\n"
            f"{board_str}\n"
            f"{col_labels}  ← column indices\n\n"
            f"Columns with space available: {valid_cols}\n"
            f"Drop your disc into one of those columns."
        )

    def get_valid_moves(self, state: Dict[str, Any], actor: str) -> List[Dict[str, Any]]:
        board = Board.from_list(state["board"])
        return [{"column": c} for c in board.valid_moves()]

    def format_board_visual(self, state: Dict[str, Any]) -> Optional[str]:
        board = state["board"]
        rows = []
        for r in range(ROWS):
            cells = [board[r][c] or "." for c in range(COLS)]
            rows.append("|" + "|".join(cells) + "|")
        return "\n".join(rows) + "\n " + " ".join(str(c) for c in range(COLS))
