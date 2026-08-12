"""Tests for the Connect Four game engine."""

import pytest

from app.services.game.connect_four import Board, minimax_best_move, ROWS, COLS


# ── Board basics ──────────────────────────────────────────────────────────────

def test_empty_board_has_all_valid_moves():
    board = Board()
    assert board.valid_moves() == list(range(COLS))


def test_drop_reduces_valid_moves_when_column_fills():
    board = Board()
    # Fill column 0 completely
    for _ in range(ROWS):
        board = board.drop(0, "player")
    assert 0 not in board.valid_moves()


def test_drop_raises_on_full_column():
    board = Board()
    for _ in range(ROWS):
        board = board.drop(3, "player")
    with pytest.raises(ValueError, match="full"):
        board.drop(3, "rival")


def test_drop_raises_on_out_of_range_column():
    board = Board()
    with pytest.raises(ValueError, match="out of range"):
        board.drop(7, "player")


def test_board_is_not_full_initially():
    board = Board()
    assert not board.is_full()


def test_board_is_full_when_all_columns_filled():
    board = Board()
    actors = ["player", "rival"]
    for row in range(ROWS):
        for col in range(COLS):
            board = board.drop(col, actors[(row + col) % 2])
    assert board.is_full()


# ── Win detection ─────────────────────────────────────────────────────────────

def test_horizontal_win():
    board = Board()
    for col in range(4):
        board = board.drop(col, "player")
    assert board.check_win("player")
    assert not board.check_win("rival")


def test_vertical_win():
    board = Board()
    for _ in range(4):
        board = board.drop(0, "rival")
    assert board.check_win("rival")


def test_diagonal_win_down_right():
    board = Board()
    # Build a ↘ diagonal for "player" at rows 5,4,3,2 cols 0,1,2,3
    # Need filler pieces to shift drop rows
    fillers = [(1, 1), (2, 2), (3, 3), (2, 2), (3, 3), (3, 3)]
    for col, _ in fillers:
        board = board.drop(col, "rival")
    for col in range(4):
        board = board.drop(col, "player")
    assert board.check_win("player")


def test_no_win_on_empty_board():
    board = Board()
    assert not board.check_win("player")
    assert not board.check_win("rival")


def test_no_false_win_with_three_in_row():
    board = Board()
    for col in range(3):
        board = board.drop(col, "player")
    assert not board.check_win("player")


# ── Minimax ───────────────────────────────────────────────────────────────────

def test_minimax_blocks_immediate_player_win():
    """AI should block an immediate winning move by the player."""
    board = Board()
    # Player has 3 in a row at cols 0,1,2 — col 3 would win
    for col in range(3):
        board = board.drop(col, "player")
        board = board.drop(6, "rival")   # rival plays elsewhere

    best = minimax_best_move(board, depth=4)
    assert best == 3, f"AI should block column 3, chose {best}"


def test_minimax_takes_immediate_win():
    """AI should take an immediate winning move rather than block."""
    board = Board()
    # Rival has 3 in a row at cols 0,1,2 — col 3 would win
    for col in range(3):
        board = board.drop(col, "rival")
        board = board.drop(6, "player")  # player plays elsewhere

    best = minimax_best_move(board, depth=4)
    assert best == 3, f"AI should win at column 3, chose {best}"


def test_minimax_returns_valid_column():
    board = Board()
    # Make some random moves
    for col in [3, 3, 2, 4, 1, 5]:
        board = board.drop(col, "player" if col % 2 == 0 else "rival")
    best = minimax_best_move(board, depth=3)
    assert best in board.valid_moves()


# ── Serialisation ─────────────────────────────────────────────────────────────

def test_board_to_list_and_back():
    board = Board()
    board = board.drop(3, "player")
    board = board.drop(4, "rival")
    grid = board.to_list()
    restored = Board.from_list(grid)
    assert restored.to_list() == grid


def test_drop_row_returns_correct_row():
    board = Board()
    assert board.drop_row(0) == ROWS - 1  # bottom row on empty column
    board = board.drop(0, "player")
    assert board.drop_row(0) == ROWS - 2
