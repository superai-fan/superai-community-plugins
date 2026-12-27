"""Unit tests for dice-pool-econ plugin."""

from __future__ import annotations

import pytest

from src.dice_pool_econ import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_dice_pool,
    compute_combo_odds,
    handle_tool_call,
    hypergeometric_draw,
    simulate_mulligan,
)


def test_hypergeometric_draw_exact() -> None:
    # Draw 2 from 4 aces + 48 non-aces (52 cards)
    res = hypergeometric_draw(deck_size=52, success_cards=4, draws=2, target_hits=2)
    assert abs(res["p_exact"] - (6 / 1326)) < 1e-5
    assert res["p_exact"] == res["p_at_least"]

    opening = hypergeometric_draw(deck_size=40, success_cards=3, draws=5, target_hits=1)
    assert 0.33 < opening["p_at_least"] < 0.35


def test_compute_combo_odds_two_card_combo() -> None:
    # Probability of drawing >=1 A (4 copies) and >=1 B (4 copies) in 7 cards from 40
    res = compute_combo_odds(
        deck_size=40,
        draws=7,
        requirements=[{"name": "A", "copies": 4, "min_count": 1}, {"name": "B", "copies": 4, "min_count": 1}],
    )
    assert 0.25 < res["p_combo"] < 0.40
    assert res["expected_attempts_for_combo"] > 2.0


def test_compute_combo_impossible() -> None:
    res = compute_combo_odds(
        deck_size=20,
        draws=2,
        requirements=[{"name": "A", "copies": 2, "min_count": 2}, {"name": "B", "copies": 2, "min_count": 1}],
    )
    assert res["p_combo"] == 0.0


def test_simulate_mulligan_improves_consistency() -> None:
    res = simulate_mulligan(
        deck_size=60,
        resource_cards=24,
        min_resources=2,
        max_resources=4,
        hand_size=7,
        trials=3000,
        seed=99,
    )
    assert res["after_one_mulligan_rate"] > res["natural_keep_rate"]
    assert res["consistency_gain"] > 0.10


def test_dice_pool_sum_and_advantage() -> None:
    two_d6 = analyze_dice_pool(2, 6, mode="sum")
    assert two_d6["expected_value"] == 7.0
    assert two_d6["total_outcomes"] == 36

    adv = analyze_dice_pool(2, 20, mode="keep_highest")
    assert abs(adv["expected_value"] - 13.825) < 0.01

    dis = analyze_dice_pool(2, 20, mode="keep_lowest")
    assert abs(dis["expected_value"] - 7.175) < 0.01


def test_dice_pool_count_successes() -> None:
    pool = analyze_dice_pool(5, 6, mode="count_successes", target_number=5)
    assert abs(pool["single_die_success_prob"] - 0.3333) < 0.001
    assert abs(pool["expected_value"] - (5 / 3)) < 0.001


def test_handle_tool_call_dispatch() -> None:
    assert PLUGIN_ID == "superai-dice-pool-econ"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("analyze_dice_pool", {"dice": 1, "sides": 6})
    assert out["expected_value"] == 3.5


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad", {})
    with pytest.raises(ValueError, match="success_cards"):
        hypergeometric_draw(10, 12, 3)
    with pytest.raises(ValueError, match="dice must be"):
        analyze_dice_pool(12, 6)
    with pytest.raises(ValueError, match="Unsupported mode"):
        analyze_dice_pool(2, 6, mode="explode")
