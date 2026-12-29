"""Unit tests for trivia-jeopardy plugin."""

from __future__ import annotations

import pytest

from src.trivia_jeopardy import (
    PLUGIN_ID,
    TOOL_SPEC,
    export_board_html,
    handle_tool_call,
    recommend_final_wager,
    score_game_ledger,
    validate_trivia_board,
)


def _sample_board() -> list[dict]:
    return [
        {
            "name": "Science",
            "clues": [
                {"value": 200, "prompt": "H2O common name?", "answer": "Water"},
                {"value": 400, "prompt": "Speed of light unit?", "answer": "m/s", "daily_double": True},
            ],
        },
        {
            "name": "History",
            "clues": [
                {"value": 200, "prompt": "Ancient Egyptian paper?", "answer": "Papyrus"},
                {"value": 400, "prompt": "Printing press inventor?", "answer": "Gutenberg"},
            ],
        },
    ]


def test_validate_clean_board() -> None:
    res = validate_trivia_board(_sample_board())
    assert res["valid"] is True
    assert res["total_clues"] == 4
    assert res["daily_double_count"] == 1
    assert res["total_board_value"] == 1200


def test_validate_board_flags_errors_and_warnings() -> None:
    bad = [
        {"name": "Cat", "clues": [{"value": 400, "prompt": "P1", "answer": "A1"}, {"value": 200, "prompt": "P1", "answer": ""}]},
        {"name": "Cat", "clues": [{"value": 0, "prompt": "", "answer": "A"}]},
    ]
    res = validate_trivia_board(bad)
    assert res["valid"] is False
    codes = {i["code"] for i in res["issues"]}
    assert "duplicate_category" in codes
    assert "non_increasing_value" in codes
    assert "empty_answer" in codes
    assert "uneven_grid" in codes


def test_score_game_ledger_with_daily_double_and_streaks() -> None:
    events = [
        {"team": "Alpha", "value": 200, "outcome": "correct"},
        {"team": "Alpha", "value": 400, "wager": 600, "outcome": "correct"},
        {"team": "Beta", "value": 400, "outcome": "wrong"},
        {"team": "Beta", "value": 200, "outcome": "pass"},
    ]
    res = score_game_ledger(["Alpha", "Beta"], events)
    assert res["standings"][0]["team"] == "Alpha"
    assert res["standings"][0]["score"] == 800
    assert res["standings"][0]["max_streak"] == 2
    assert res["standings"][1]["score"] == -400
    assert res["tied_for_first"] is False


def test_recommend_final_wager_cover_and_lockout() -> None:
    cover = recommend_final_wager({"Alice": 12000, "Bob": 8000}, "Alice")
    assert cover["status"] == "leader_cover_needed"
    assert cover["recommended_wager"] == 4001

    lockout = recommend_final_wager({"Alice": 15000, "Bob": 6000}, "Alice")
    assert lockout["status"] == "runaway_lockout"
    assert lockout["recommended_wager"] == 0
    assert lockout["max_safe_wager"] == 2999


def test_recommend_wager_trailing_and_ineligible() -> None:
    trail = recommend_final_wager({"Alice": 10000, "Bob": 7000}, "Bob")
    assert trail["status"] == "trailing"
    assert trail["deficit"] == 3000

    neg = recommend_final_wager({"Alice": 1000, "Bob": -200}, "Bob")
    assert neg["recommended_wager"] == 0


def test_export_board_html_zero_cdn() -> None:
    out = export_board_html(_sample_board(), answered_keys=["0:0"], title="Quiz <Night>")
    assert out["zero_cdn"] is True
    assert "Quiz &lt;Night&gt;" in out["html"]
    assert "$400" in out["html"]
    assert "class='done'" in out["html"]
    assert "cdn." not in out["html"]


def test_handle_tool_call_dispatch() -> None:
    assert PLUGIN_ID == "superai-trivia-jeopardy"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("validate_trivia_board", {"categories": _sample_board()})
    assert out["valid"] is True


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    with pytest.raises(ValueError, match="cannot be empty"):
        validate_trivia_board([])
    with pytest.raises(ValueError, match="Unknown team"):
        score_game_ledger(["A"], [{"team": "Z", "value": 100, "outcome": "correct"}])
    with pytest.raises(ValueError, match="not found"):
        recommend_final_wager({"A": 100, "B": 200}, "C")
