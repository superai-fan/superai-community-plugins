"""Unit tests for connect4-minimax."""

import pytest

from src.connect4_minimax import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_threats,
    handle_tool_call,
    render_board,
    solve_best_move,
    validate_board,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-connect4-minimax"
    names = {t["name"] for t in TOOL_SPEC}
    assert names == {"validate_board", "analyze_threats", "solve_best_move", "render_board"}


def test_validate_horizontal_win_from_moves() -> None:
    # X plays 0,1,2,3 on bottom row; O plays 0,1,2 above X
    res = validate_board(moves=[0, 0, 1, 1, 2, 2, 3])
    assert res["valid"] is True
    assert res["status"] == "X_wins"
    assert res["winner"] == "X"
    assert res["counts"] == {"X": 4, "O": 3, "total": 7}
    assert res["winning_line"] == [[5, 0], [5, 1], [5, 2], [5, 3]]


def test_validate_diagonal_win_and_one_indexed() -> None:
    moves_1idx = [1, 2, 2, 3, 3, 4, 3, 4, 4, 1, 4]
    res = validate_board(moves=moves_1idx, one_indexed=True)
    assert res["valid"] is True
    assert res["winner"] == "X"
    assert len(res["winning_line"]) == 4


def test_validate_detects_gravity_and_parity_errors() -> None:
    rows = [
        ".......",
        ".......",
        ".......",
        "...X...",
        ".......",
        "...O..O",
    ]
    res = validate_board(rows=rows)
    assert res["valid"] is False
    assert res["status"] == "invalid"
    assert any("Floating" in msg for msg in res["issues"])
    assert any("parity" in msg for msg in res["issues"])


def test_analyze_threats_finds_immediate_win_and_block() -> None:
    # X has three in col 3 (rows 5,4,3); O has three in col 2 (rows 5,4,3)
    res_x = analyze_threats(moves=[3, 2, 3, 2, 3, 2])
    assert 3 in res_x["immediate_wins"]
    assert 2 in res_x["must_block"]
    assert res_x["player"] == "X"


def test_analyze_threats_detects_fork_move() -> None:
    # Bottom row: . X X . . . . (X to move creates ..XX..X -> wait let's place .O.XX.O? simpler: bottom X at 2,4)
    rows = [
        ".......",
        ".......",
        ".......",
        ".......",
        "..O.O..",
        "..X.X..",
    ]
    res = analyze_threats(rows=rows, player="X")
    # Playing col 3 gives X three in a row at (5,2),(5,3),(5,4) threatening both col 1 and col 5
    assert 3 in res["fork_moves"]


def test_solve_best_move_takes_winning_and_blocking_moves() -> None:
    # X wins immediately in col 3
    win = solve_best_move(moves=[3, 0, 3, 1, 3, 2], depth=3)
    assert win["best_column"] == 3
    assert win["forced_win"] is True
    assert win["principal_variation"][0] == 3

    # X must block O's 3-in-a-row threat in col 2
    block = solve_best_move(moves=[0, 2, 5, 2, 6, 2], depth=4)
    assert block["best_column"] == 2


def test_render_board_ascii_svg_and_dispatch_errors() -> None:
    rendered = render_board(moves=[3, 3, 4, 2, 5, 2, 6], format="both", highlight_col=3, title="Demo")
    assert "0" in rendered["ascii"] and "6" in rendered["ascii"]
    svg = rendered["svg"]
    assert svg.startswith("<svg") and 'xmlns="http://www.w3.org/2000/svg"' in svg
    assert "<script" not in svg.lower() and "cdn." not in svg.lower()

    via_dispatch = handle_tool_call("validate_board", {"moves": [3, 2]})
    assert via_dispatch["next_player"] == "X"

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("no_such_tool", {})
    with pytest.raises(ValueError, match="depth"):
        solve_best_move(moves=[3], depth=9)
