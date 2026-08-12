"""Tests for the Elo service."""

import pytest

from app.services.elo_service import (
    apply_elo_delta,
    compute_elo_delta,
    elo_to_tier,
    expected_score,
    resolve_match_outcome,
    shadow_elo_target,
    update_streak,
)


# ── expected_score ────────────────────────────────────────────────────────────

def test_expected_score_equal_elo():
    score = expected_score(1000, 1000)
    assert abs(score - 0.5) < 0.001


def test_expected_score_higher_elo_player():
    score = expected_score(1200, 1000)
    assert score > 0.5


def test_expected_score_lower_elo_player():
    score = expected_score(800, 1200)
    assert score < 0.5


# ── compute_elo_delta ──────────────────────────────────────────────────────────

def test_win_against_equal_gives_positive_delta():
    delta = compute_elo_delta(1000, 1000, "win", k=32)
    assert delta > 0
    assert delta == 16  # expected: 32 * (1 - 0.5) = 16


def test_loss_against_equal_gives_negative_delta():
    delta = compute_elo_delta(1000, 1000, "loss", k=32)
    assert delta < 0
    assert delta == -16


def test_draw_against_equal_gives_zero_delta():
    delta = compute_elo_delta(1000, 1000, "draw", k=32)
    assert delta == 0


def test_win_against_much_higher_gives_large_gain():
    delta = compute_elo_delta(1000, 1500, "win", k=32)
    assert delta > 20  # significant upset bonus


def test_loss_against_much_lower_gives_large_penalty():
    delta = compute_elo_delta(1500, 1000, "loss", k=32)
    assert delta < -20


# ── apply_elo_delta ───────────────────────────────────────────────────────────

def test_apply_delta_floors_at_100():
    new_elo = apply_elo_delta(110, -50)
    assert new_elo == 100  # floored at 100


def test_apply_delta_normal():
    new_elo = apply_elo_delta(1000, 16)
    assert new_elo == 1016


# ── elo_to_tier ───────────────────────────────────────────────────────────────

@pytest.mark.parametrize("elo,expected_tier", [
    (900,  "Bronze"),
    (1000, "Silver"),
    (1200, "Gold"),
    (1400, "Platinum"),
    (1600, "Diamond"),
    (2000, "Diamond"),
])
def test_elo_to_tier(elo, expected_tier):
    assert elo_to_tier(elo) == expected_tier


# ── shadow_elo_target ──────────────────────────────────────────────────────────

def test_shadow_target_is_above_player_elo():
    target = shadow_elo_target(1000)
    assert target > 1000


def test_shadow_target_scales_with_elo():
    assert shadow_elo_target(1200) > shadow_elo_target(1000)


# ── resolve_match_outcome ─────────────────────────────────────────────────────

def test_resolve_player_win():
    delta, new_elo = resolve_match_outcome("player_win", 1000, 1000)
    assert delta > 0
    assert new_elo > 1000


def test_resolve_rival_win():
    delta, new_elo = resolve_match_outcome("rival_win", 1000, 1000)
    assert delta < 0
    assert new_elo < 1000


def test_resolve_draw():
    delta, new_elo = resolve_match_outcome("draw", 1000, 1000)
    assert delta == 0
    assert new_elo == 1000


def test_resolve_forfeit_treated_as_loss():
    delta_forfeit, _ = resolve_match_outcome("forfeit", 1000, 1000)
    delta_loss, _ = resolve_match_outcome("rival_win", 1000, 1000)
    assert delta_forfeit == delta_loss


# ── update_streak ─────────────────────────────────────────────────────────────

def test_win_extends_win_streak():
    assert update_streak(3, won=True) == 4


def test_win_resets_loss_streak():
    assert update_streak(-3, won=True) == 1


def test_loss_extends_loss_streak():
    assert update_streak(-2, won=False) == -3


def test_loss_resets_win_streak():
    assert update_streak(5, won=False) == -1
