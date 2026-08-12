"""Tic-Tac-Toe (XO) game — 3×3 grid, first to 3 in a row.

State format:
{
    "board": [
        [null, null, null],
        [null, "player", null],
        [null, null, "rival"]
    ]
}

Move format:  {"row": 0, "col": 2}
"""

from __future__ import annotations

import copy
from typing import Any, Dict, List, Optional

from app.services.game.base import BaseGame

ROWS = 3
COLS = 3


class TicTacToeGame(BaseGame):

    @property
    def game_id(self) -> str:
        return "tic-tac-toe"

    @property
    def display_name(self) -> str:
        return "Tic-Tac-Toe"

    @property
    def rules_description(self) -> str:
        return (
            "Tic-Tac-Toe is played on a 3x3 grid. "
            "Players take turns placing their mark (X or O) in an empty cell. "
            "The first player to get 3 marks in a row (horizontally, vertically, or diagonally) wins. "
            "If all 9 cells are filled with no winner, the game is a draw. "
            "The human player is 'player' (X) and you are 'rival' (O)."
        )

    @property
    def move_format_hint(self) -> str:
        return '{"row": <0-2>, "col": <0-2>}'

    def create_initial_state(self) -> Dict[str, Any]:
        return {
            "board": [[None] * COLS for _ in range(ROWS)],
        }

    def validate_move(self, state: Dict[str, Any], move_data: Dict[str, Any], actor: str) -> Optional[str]:
        row = move_data.get("row")
        col = move_data.get("col")
        if row is None or col is None:
            return "Move must include 'row' and 'col'."
        if not (0 <= row < ROWS and 0 <= col < COLS):
            return f"Row must be 0-{ROWS-1} and col must be 0-{COLS-1}."
        if state["board"][row][col] is not None:
            return f"Cell ({row}, {col}) is already occupied."
        return None

    def apply_move(self, state: Dict[str, Any], move_data: Dict[str, Any], actor: str) -> Dict[str, Any]:
        new_state = {"board": copy.deepcopy(state["board"])}
        new_state["board"][move_data["row"]][move_data["col"]] = actor
        return new_state

    def check_winner(self, state: Dict[str, Any]) -> Optional[str]:
        board = state["board"]
        # Check rows, columns, diagonals
        lines = []
        for r in range(ROWS):
            lines.append([board[r][c] for c in range(COLS)])
        for c in range(COLS):
            lines.append([board[r][c] for r in range(ROWS)])
        lines.append([board[i][i] for i in range(ROWS)])
        lines.append([board[i][ROWS - 1 - i] for i in range(ROWS)])

        for line in lines:
            if line[0] is not None and all(cell == line[0] for cell in line):
                return line[0]  # "player" or "rival"

        # Check draw (all cells filled, no winner)
        if all(board[r][c] is not None for r in range(ROWS) for c in range(COLS)):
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
            rows_str.append(" | ".join(cells))
        board_str = "\n---------\n".join(rows_str)

        empty_cells = [(r, c) for r in range(ROWS) for c in range(COLS) if board[r][c] is None]

        return (
            f"Current board (X = player, O = you/rival, . = empty):\n{board_str}\n\n"
            f"Empty positions available: {empty_cells}\n"
            f"You are playing as 'O' (rival). Choose one of the empty positions."
        )

    def get_valid_moves(self, state: Dict[str, Any], actor: str) -> List[Dict[str, Any]]:
        board = state["board"]
        return [
            {"row": r, "col": c}
            for r in range(ROWS)
            for c in range(COLS)
            if board[r][c] is None
        ]

    def format_board_visual(self, state: Dict[str, Any]) -> Optional[str]:
        board = state["board"]
        rows = []
        for r in range(ROWS):
            cells = [board[r][c] or "." for c in range(COLS)]
            rows.append(" | ".join(cells))
        return "\n---------\n".join(rows)
