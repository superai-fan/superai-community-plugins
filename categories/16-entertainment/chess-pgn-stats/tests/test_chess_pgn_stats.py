"""Unit tests for chess-pgn-stats plugin."""

from __future__ import annotations

import pytest

from src.chess_pgn_stats import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_opening_stats,
    compute_player_report,
    handle_tool_call,
    parse_pgn_collection,
    render_stats_markdown,
)

SAMPLE_PGN = """
[Event "Club Open"]
[White "Alice"]
[Black "Bob"]
[ECO "C50"]
[Opening "Italian Game"]
[Result "1-0"]

1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. Qxf7# 1-0

[Event "Club Open"]
[White "Bob"]
[Black "Alice"]
[ECO "B20"]
[Opening "Sicilian Defense"]
[Result "0-1"]

1. e4 c5 2. Nf3 d6 3. d4 cxd4 0-1

[Event "Club Open"]
[White "Carol"]
[Black "Alice"]
[ECO "B20"]
[Opening "Sicilian Defense"]
[Result "0-1"]

1. e4 c5 2. c3 Nf6 3. e5 Nd5 0-1
"""


def test_parse_pgn_collection_extracts_all_games() -> None:
    res = parse_pgn_collection(SAMPLE_PGN)
    assert res["game_count"] == 3
    assert res["result_counts"]["1-0"] == 1
    assert res["result_counts"]["0-1"] == 2
    assert res["games"][0]["termination"] == "checkmate"


def test_analyze_opening_stats_and_repertoire_gaps() -> None:
    stats = analyze_opening_stats(SAMPLE_PGN, min_games_for_gap=2)
    assert stats["total_games"] == 3
    assert stats["unique_openings"] == 2
    assert stats["openings"][0]["eco"] == "B20"
    assert stats["openings"][0]["white_score_pct"] == 0.0
    assert len(stats["repertoire_gaps"]) == 1


def test_compute_player_report_color_splits() -> None:
    rep = compute_player_report(SAMPLE_PGN, "Alice")
    assert rep["games_played"] == 3
    assert rep["wins"] == 3
    assert rep["overall_score_pct"] == 100.0
    assert rep["as_white"]["games"] == 1
    assert rep["as_black"]["games"] == 2


def test_compute_player_report_no_matches() -> None:
    rep = compute_player_report(SAMPLE_PGN, "Nobody")
    assert rep["games_played"] == 0
    assert rep["overall_score_pct"] == 0.0


def test_render_stats_markdown_table() -> None:
    md = render_stats_markdown(SAMPLE_PGN, title="Spring League")
    assert "# Spring League" in md["markdown"]
    assert "| B20 | Sicilian Defense |" in md["markdown"]


def test_strip_pgn_comments_and_variations() -> None:
    pgn = '[Result "1/2-1/2"]\n1. e4 {center} e5 (1... c5) 2. Nf3 Nf6 1/2-1/2'
    parsed = parse_pgn_collection(pgn)
    assert parsed["games"][0]["ply_count"] == 4
    assert parsed["games"][0]["result"] == "1/2-1/2"


def test_handle_tool_call_dispatch() -> None:
    assert PLUGIN_ID == "superai-chess-pgn-stats"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("analyze_opening_stats", {"pgn_text": SAMPLE_PGN})
    assert out["total_games"] == 3


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    with pytest.raises(ValueError, match="cannot be empty"):
        parse_pgn_collection("   ")
    with pytest.raises(ValueError, match="cannot be empty"):
        compute_player_report(SAMPLE_PGN, "")
