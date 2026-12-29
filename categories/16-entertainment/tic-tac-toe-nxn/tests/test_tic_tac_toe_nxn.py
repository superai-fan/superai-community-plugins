"""Unit tests for tic-tac-toe-nxn."""

import pytest

from src.tic_tac_toe_nxn import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_threats,
    handle_tool_call,
    render_board,
    solve_best_move,
    validate_board,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-tic-tac-toe-nxn"
    assert {t["name"] for t in TOOL_SPEC} == {
        "validate_board",
        "analyze_threats",
        "solve_best_move",
        "render_board",
    }


def test_validate_standard_and_misere_winner() -> None:
    rows = ["XXX", "OO.", "..."]
    std = validate_board(rows, k=3, misere=False)
    assert std["valid"] is True
    assert std["winner"] == "X"
    assert std["line_maker"] == "X"

    mis = validate_board(rows, k=3, misere=True)
    assert mis["valid"] is True
    assert mis["winner"] == "O"
    assert mis["status"] == "O_wins"


def test_validate_gravity_rule() -> None:
    bad = ["X...", "....", "....", "O..."]
    res_bad = validate_board(bad, k=3, gravity=True)
    assert res_bad["valid"] is False
    assert any("Gravity" in msg for msg in res_bad["issues"])

    good = ["....", "....", "X...", "O..."]
    res_good = validate_board(good, k=3, gravity=True)
    assert res_good["valid"] is True
    assert len(res_good["legal_moves"]) == 4


def test_analyze_threats_win_block_and_misere() -> None:
    rows = ["XX.", "OO.", "..."]
    res = analyze_threats(rows, k=3, player="X")
    assert [0, 2] in res["immediate_wins"]
    assert [1, 2] in res["must_block"]

    mis = analyze_threats(rows, k=3, player="X", misere=True)
    assert [0, 2] in mis["self_losing_moves"]
    assert [0, 2] not in mis["safe_moves"]


def test_solve_3x3_exact_win_and_draw() -> None:
    win = solve_best_move(["XX.", "OO.", "..."], k=3, player="X")
    assert win["exact"] is True
    assert win["best_move"] == [0, 2]
    assert win["projected_outcome"] == "X_forced_win"

    draw = solve_best_move(["...", "...", "..."], k=3, player="X")
    assert draw["exact"] is True
    assert draw["projected_outcome"] == "draw"


def test_solve_misere_avoids_self_loss() -> None:
    rows = ["XX.", "O.O", ".OX"]
    res = solve_best_move(rows, k=3, player="X", misere=True)
    assert res["best_move"] != [0, 2]


def test_solve_4x4_heuristic_and_render_svg() -> None:
    rows4 = ["X.O.", ".XO.", "....", "...."]
    sol = solve_best_move(rows4, k=3, player="X", depth=2)
    assert sol["exact"] is False
    assert sol["best_move"] is not None

    ren = render_board(["XXX", "OO.", "..."], k=3, format="both", title="Win")
    assert "x x x" in ren["ascii"]
    svg = ren["svg"]
    assert svg.startswith("<svg") and 'xmlns="http://www.w3.org/2000/svg"' in svg
    assert "<script" not in svg.lower() and "cdn." not in svg.lower()


def test_dispatch_and_validation_errors() -> None:
    out = handle_tool_call("validate_board", {"rows": ["...", "...", "..."]})
    assert out["status"] == "ongoing"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    with pytest.raises(ValueError, match="square"):
        validate_board(["...", "..", "..."])
