"""Unit tests for nim-game-theory."""

import pytest

from src.nim_game_theory import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_nim,
    analyze_wythoff_or_takeaway,
    compute_subtraction_grundy,
    handle_tool_call,
    simulate_nim_match,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-nim-game-theory"
    assert {t["name"] for t in TOOL_SPEC} == {
        "analyze_nim",
        "compute_subtraction_grundy",
        "analyze_wythoff_or_takeaway",
        "simulate_nim_match",
    }


def test_analyze_nim_normal_winning_and_losing() -> None:
    win = analyze_nim([3, 4, 5], misere=False)
    assert win["nim_sum"] == 2
    assert win["position_type"] == "N-position"
    assert win["winning_move_count"] == 1
    assert win["winning_moves"][0]["resulting_heaps"] == [1, 4, 5]

    lose = analyze_nim([1, 2, 3], misere=False)
    assert lose["nim_sum"] == 0
    assert lose["position_type"] == "P-position"
    assert lose["winning_moves"] == []


def test_analyze_nim_misere_endgame_rules() -> None:
    # One heap > 1: reduce to 1 so odd number of 1s remain
    res = analyze_nim([1, 1, 5], misere=True)
    assert res["current_player_wins"] is True
    assert res["winning_moves"][0]["resulting_heaps"] == [1, 1, 1]

    # Three size-1 heaps -> losing in Misere
    lose = analyze_nim([1, 1, 1], misere=True)
    assert lose["current_player_wins"] is False


def test_compute_subtraction_grundy_classic_1_3_4() -> None:
    res = compute_subtraction_grundy([1, 3, 4], max_n=14, heaps=[7, 10])
    # Known period-7 pattern: 0,1,0,1,2,3,2
    assert res["grundy_values"][:7] == [0, 1, 0, 1, 2, 3, 2]
    assert res["detected_period"] == 7
    assert res["losing_single_heaps"] == [0, 2, 7, 9, 14]
    assert res["multi_heap"]["position_type"] == "N-position"


def test_analyze_wythoff_cold_and_hot_pairs() -> None:
    # Cold pairs: (0,0), (1,2), (3,5), (4,7)
    cold = analyze_wythoff_or_takeaway(4, 7)
    assert cold["is_cold_position"] is True
    assert cold["position_type"] == "P-position"

    hot = analyze_wythoff_or_takeaway(5, 7)
    assert hot["is_cold_position"] is False
    assert len(hot["winning_moves"]) >= 1


def test_simulate_nim_match_normal_and_misere() -> None:
    sim1 = simulate_nim_match([3, 4, 5], misere=False, p2_strategy="take_one")
    assert sim1["winner"] == "P1"
    assert sim1["turns"] >= 1

    sim2 = simulate_nim_match([1, 1, 4], misere=True, p2_strategy="optimal")
    assert sim2["winner"] == "P1"


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        analyze_nim([])
    with pytest.raises(ValueError, match="non-negative"):
        analyze_nim([-1, 2])
    with pytest.raises(ValueError, match="positive"):
        compute_subtraction_grundy([0, -2])


def test_handle_tool_call_dispatch() -> None:
    out = handle_tool_call("analyze_nim", {"heaps": [1, 2, 3]})
    assert out["nim_sum"] == 0
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
