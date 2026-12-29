"""Unit tests for word-anagram-game."""

import pytest

from src.word_anagram_game import (
    PLUGIN_ID,
    TOOL_SPEC,
    generate_board,
    handle_tool_call,
    render_board_html,
    score_words,
    solve_grid,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-word-anagram-game"
    assert {t["name"] for t in TOOL_SPEC} == {
        "generate_board",
        "solve_grid",
        "score_words",
        "render_board_html",
    }


def test_generate_board_deterministic() -> None:
    b1 = generate_board(seed=77)
    b2 = generate_board(seed=77)
    assert b1 == b2
    assert len(b1["rows"]) == 4
    assert all(len(r) == 4 and r.isalpha() for r in b1["rows"])


def test_solve_grid_finds_exact_paths() -> None:
    rows = ["CATS", "OREN", "PALE", "DISH"]
    res = solve_grid(rows, dictionary=["CATS", "CARE", "PALE", "DISH", "ZZZZ"], min_length=3)
    words = {w["word"] for w in res["words"]}
    assert "CATS" in words
    assert "PALE" in words
    assert "DISH" in words
    assert "ZZZZ" not in words


def test_solve_grid_builtin_dictionary() -> None:
    rows = ["CATS", "OREN", "PALE", "DISH"]
    res = solve_grid(rows, min_length=3, scoring="rarity")
    assert res["found_count"] >= 4
    assert res["total_points"] > 0


def test_score_words_boggle_vs_rarity_and_validation() -> None:
    rows = ["CATS", "OREN", "PALE", "DISH"]
    res = score_words(["CATS", "cats", "NOPE"], rows=rows, scoring="boggle")
    assert res["unique_count"] == 2
    assert res["invalid_words"] == ["NOPE"]
    assert res["total_points"] == 1

    rar = score_words(["QUIZ"], scoring="rarity")
    assert rar["total_points"] == 22


def test_render_board_html_zero_cdn_and_highlight() -> None:
    rows = ["CATS", "OREN", "PALE", "DISH"]
    out = render_board_html(rows, highlight_word="CATS", title="Demo Grid")
    assert out["highlight_found"] is True
    assert len(out["highlight_path"]) == 4
    assert out["svg"].startswith("<svg") and 'xmlns="http://www.w3.org/2000/svg"' in out["svg"]
    assert "<script" not in out["html"].lower() and "cdn." not in out["html"].lower()


def test_score_words_long_word_boggle_tiers() -> None:
    res = score_words(["CAT", "CODE", "APPLE", "PUZZLE", "TESTING", "ALGORITHMS"], scoring="boggle")
    by_word = {e["word"]: e["points"] for e in res["entries"]}
    assert by_word == {"CAT": 1, "CODE": 1, "APPLE": 2, "PUZZLE": 3, "TESTING": 5, "ALGORITHMS": 11}


def test_dispatch_and_validation_errors() -> None:
    out = handle_tool_call("generate_board", {"seed": 12})
    assert out["size"] == 4
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    with pytest.raises(ValueError, match="3..6"):
        solve_grid(["AB", "CD"])
