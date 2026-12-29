"""Unit tests for word-search-multi."""

import pytest

from src.word_search_multi import (
    PLUGIN_ID,
    TOOL_SPEC,
    generate_word_search,
    handle_tool_call,
    render_puzzle,
    solve_word_search,
    verify_puzzle,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-word-search-multi"
    assert {t["name"] for t in TOOL_SPEC} == {
        "generate_word_search",
        "solve_word_search",
        "verify_puzzle",
        "render_puzzle",
    }


def test_generate_english_deterministic_and_solvable() -> None:
    words = ["PYTHON", "PUZZLE", "SEARCH", "LOGIC", "GRID"]
    g1 = generate_word_search(words, size=10, difficulty="hard", seed=42)
    g2 = generate_word_search(words, size=10, difficulty="hard", seed=42)
    assert g1 == g2
    assert g1["placed_count"] == len(words)
    assert g1["unplaced_words"] == []
    solved = solve_word_search(g1["rows"], words, difficulty="hard")
    assert solved["all_found"] is True


def test_generate_cjk_word_search() -> None:
    words = ["星辰大海", "春暖花开", "山河湖海"]
    res = generate_word_search(words, size=7, difficulty="medium", seed=17)
    assert res["placed_count"] == 3
    solved = solve_word_search(res["rows"], words, difficulty="medium")
    assert solved["all_found"] is True


def test_verify_puzzle_metrics() -> None:
    words = ["CAT", "DOG", "BIRD"]
    res = generate_word_search(words, size=7, difficulty="easy", seed=5)
    audit = verify_puzzle(res["rows"], words, difficulty="easy")
    assert audit["valid"] is True
    assert audit["missing_words"] == []
    assert audit["covered_cells"] >= 8
    assert all(d in {"E", "S"} for d in audit["direction_distribution"])


def test_solve_detects_missing_words() -> None:
    rows = ["ABCD", "EFGH", "IJKL", "MNOP"]
    res = solve_word_search(rows, ["ABC", "AEI", "ZZZZ"], difficulty="easy")
    assert res["all_found"] is False
    assert res["missing_words"] == ["ZZZZ"]
    assert res["found_count"] == 2


def test_render_puzzle_zero_cdn_svg_and_html() -> None:
    out = render_puzzle(["LOGIC", "CHESS", "MUSIC"], size=8, show_answers=True, seed=11, title="Demo")
    assert out["svg"].startswith("<svg") and 'xmlns="http://www.w3.org/2000/svg"' in out["svg"]
    assert "#fef08a" in out["svg"]
    assert "<script" not in out["html"].lower() and "cdn." not in out["html"].lower()


def test_prefer_overlaps_reuses_matching_letters() -> None:
    words = ["STAR", "ARTS", "RATS", "TARS"]
    res = generate_word_search(words, size=6, difficulty="hard", seed=3, prefer_overlaps=True)
    assert res["placed_count"] == 4
    assert res["density"] > 0


def test_dispatch_and_validation_errors() -> None:
    out = handle_tool_call("generate_word_search", {"words": ["CODE", "DATA"], "size": 6})
    assert out["placed_count"] == 2
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    with pytest.raises(ValueError, match="exceeds grid size"):
        generate_word_search(["SUPERCALIFRAGILISTIC"], size=6)
