"""Unit tests for othello-referee."""

import pytest

from src.othello_referee import (
    PLUGIN_ID,
    TOOL_SPEC,
    apply_moves,
    evaluate_position,
    handle_tool_call,
    legal_moves,
    render_board,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-othello-referee"
    assert {t["name"] for t in TOOL_SPEC} == {
        "legal_moves",
        "apply_moves",
        "evaluate_position",
        "render_board",
    }


def test_initial_legal_moves_for_black() -> None:
    res = legal_moves(player="B")
    assert res["legal_count"] == 4
    assert {m["move"] for m in res["moves"]} == {"d3", "c4", "f5", "e6"}
    assert all(m["flip_count"] == 1 for m in res["moves"])
    assert res["counts"] == {"B": 2, "W": 2, "empty": 60}


def test_apply_moves_opening_sequence() -> None:
    res = apply_moves(["d3", "c3", "c4", "c5", "b4"])
    assert res["valid"] is True
    assert res["plies_played"] == 5
    assert res["next_player"] == "W"
    assert res["counts"]["B"] + res["counts"]["W"] == 9
    assert res["history"][0]["flipped_coords"] == ["d4"]


def test_apply_moves_rejects_illegal_move_and_illegal_pass() -> None:
    with pytest.raises(ValueError, match="Illegal move"):
        apply_moves(["a1"])
    with pytest.raises(ValueError, match="Illegal pass"):
        apply_moves(["pass"])


def test_pass_detection_and_game_over() -> None:
    # Black has no legal move while White still can flip
    rows = ["WWWWWWWW"] * 6 + [
        "WWWWWWB.",
        "WWWWWWW.",
    ]
    res_b = legal_moves(rows=rows, player="B")
    assert res_b["legal_count"] == 0
    assert res_b["must_pass"] is True
    assert res_b["game_over"] is False
    full_w = ["WWWWWWWW"] * 8
    res_done = legal_moves(rows=full_w, player="B")
    assert res_done["game_over"] is True
    assert res_done["must_pass"] is False


def test_evaluate_position_prefers_corner() -> None:
    rows = [
        ".WW.....",
        "B.......",
        "B.......",
        "........",
        "........",
        "........",
        "........",
        "........",
    ]
    ev = evaluate_position(rows=rows, player="B", depth=1)
    assert "a1" not in ev["move_scores"] or ev["best_move"] == "a1"
    # Give B an explicit flip into corner a1
    rows_corner = [
        ".WB.....",
        "WW......",
        "B.......",
        "........",
        "........",
        "........",
        "........",
        "........",
    ]
    ev2 = evaluate_position(rows=rows_corner, player="B", depth=2)
    assert ev2["best_move"] == "a1"
    assert ev2["static_breakdown"]["corner_score"] == 0


def test_render_board_ascii_and_svg() -> None:
    out = render_board(moves=["d3", "c3"], show_legal=True, format="both", title="Opening")
    assert "*" in out["ascii"]
    assert "a b c d e f g h" in out["ascii"]
    svg = out["svg"]
    assert svg.startswith("<svg") and 'xmlns="http://www.w3.org/2000/svg"' in svg
    assert "<script" not in svg.lower() and "cdn." not in svg.lower()


def test_dispatch_and_validation_errors() -> None:
    out = handle_tool_call("legal_moves", {"player": "W"})
    assert out["legal_count"] == 4
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown", {})
    with pytest.raises(ValueError, match="depth"):
        evaluate_position(depth=5)
