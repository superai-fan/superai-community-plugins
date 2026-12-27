"""Unit tests for crossword-grid-gen plugin."""

from __future__ import annotations

import pytest

from src.crossword_grid_gen import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_crossword_grid,
    export_puzzle_html,
    generate_crossword,
    generate_word_search,
    handle_tool_call,
)


def _sample_entries() -> list[dict[str, str]]:
    return [
        {"word": "PYTHON", "clue": "Scripting language"},
        {"word": "THEORY", "clue": "Systematic framework"},
        {"word": "ORBIT", "clue": "Curved path in space"},
        {"word": "NODE", "clue": "Graph vertex"},
        {"word": "TOKEN", "clue": "Atomic lexical unit"},
    ]


def test_generate_crossword_intersects_and_numbers() -> None:
    cw = generate_crossword(_sample_entries(), seed=42)
    assert cw["puzzle_type"] == "crossword"
    assert cw["placed_count"] >= 4
    assert cw["total_intersections"] >= 3
    assert len(cw["across_clues"]) + len(cw["down_clues"]) == cw["placed_count"]
    assert cw["audit"]["white_cells_connected"] is True


def test_generate_crossword_is_deterministic() -> None:
    a = generate_crossword(_sample_entries(), seed=7)
    b = generate_crossword(_sample_entries(), seed=7)
    assert a["solution_rows"] == b["solution_rows"]
    assert a["across_clues"] == b["across_clues"]


def test_generate_word_search_places_and_verifies_coordinates() -> None:
    ws = generate_word_search(["STAR", "MOON", "COMET", "ORBIT"], size=10, seed=11)
    assert ws["word_count"] == 4
    assert ws["unplaced_words"] == []
    grid = ws["puzzle_rows"]
    for placement in ws["placements"]:
        word = placement["word"]
        sr, sc = placement["start"]
        dr, dc = placement["direction"]
        reconstructed = "".join(grid[sr + i * dr][sc + i * dc] for i in range(len(word)))
        assert reconstructed == word


def test_word_search_respects_no_diagonals_no_backwards() -> None:
    ws = generate_word_search(["ALPHA", "BETA", "GAMMA"], size=10, allow_diagonals=False, allow_backwards=False, seed=3)
    for p in ws["placements"]:
        assert p["direction"] in ([0, 1], [1, 0])


def test_audit_crossword_grid_symmetry_and_connectivity() -> None:
    sym = [
        "ABC#D",
        "EF#GH",
        "I###J",
        "KL#MN",
        "O#PQR",
    ]
    res = audit_crossword_grid(sym, block_char="#")
    assert res["rotational_symmetry_180"] is True
    assert res["white_cells_connected"] is False

    conn = [
        "ABC",
        "D#E",
        "FGH",
    ]
    cres = audit_crossword_grid(conn)
    assert cres["rotational_symmetry_180"] is True
    assert cres["white_cells_connected"] is True


def test_export_puzzle_html_zero_cdn_and_escaped() -> None:
    cw = generate_crossword([{"word": "CODE", "clue": "A < B & C"}, {"word": "DATA", "clue": "Facts"}], seed=5)
    out = export_puzzle_html(cw, title="Weekly <Puzzle>", show_solution=False)
    assert out["zero_cdn"] is True
    assert "http://" not in out["html"]
    assert "https://" not in out["html"]
    assert "Weekly &lt;Puzzle&gt;" in out["html"]
    assert "A &lt; B &amp; C" in out["html"]


def test_export_word_search_html_solution_mode() -> None:
    ws = generate_word_search(["CAT", "DOG"], size=6, seed=1)
    out = export_puzzle_html(ws, title="Pets", show_solution=True)
    assert "Word Bank" in out["html"]
    assert "CAT" in out["html"]


def test_handle_tool_call_and_validation_errors() -> None:
    assert PLUGIN_ID == "superai-crossword-grid-gen"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("generate_word_search", {"words": ["SUN", "SKY"], "size": 8})
    assert out["word_count"] == 2
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown", {})
    with pytest.raises(ValueError, match="at least 2 ASCII letters"):
        generate_crossword(["A"])
    with pytest.raises(ValueError, match="Unsupported puzzle_type"):
        export_puzzle_html({"puzzle_type": "maze"})
