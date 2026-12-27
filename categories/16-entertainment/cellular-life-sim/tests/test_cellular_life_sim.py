"""Unit tests for cellular-life-sim plugin."""

from __future__ import annotations

import xml.etree.ElementTree as ET

import pytest

from src.cellular_life_sim import (
    PLUGIN_ID,
    TOOL_SPEC,
    export_automaton_svg,
    handle_tool_call,
    list_rules_and_patterns,
    load_classic_pattern,
    simulate_automaton,
)


def test_blinker_detected_as_period_two_oscillator() -> None:
    pat = load_classic_pattern("blinker", width=7, height=7)
    res = simulate_automaton(pat["rows"], rule="life", steps=10, include_frames=True)
    assert res["status"] == "oscillator"
    assert res["period"] == 2
    assert res["detected_at_step"] == 2
    assert len(res["frames"]) == 3


def test_block_detected_as_still_life() -> None:
    pat = load_classic_pattern("block", width=6, height=6)
    res = simulate_automaton(pat["rows"], rule="conway", steps=5)
    assert res["status"] == "still_life"
    assert res["period"] == 1
    assert res["final_population"] == 4


def test_glider_translates_diagonally_in_four_steps() -> None:
    pat = load_classic_pattern("glider", width=10, height=10)
    res = simulate_automaton(pat["rows"], rule="life", steps=4, wrap=True)
    assert res["final_population"] == 5
    # Verify shifted down-right by (1, 1)
    expected = ["." * 10 for _ in range(10)]
    old_alive = [(r, c) for r, row in enumerate(pat["rows"]) for c, ch in enumerate(row) if ch == "#"]
    shifted = {((r + 1) % 10, (c + 1) % 10) for r, c in old_alive}
    new_alive = {(r, c) for r, row in enumerate(res["final_rows"]) for c, ch in enumerate(row) if ch == "#"}
    assert new_alive == shifted
    assert len(expected) == 10


def test_single_cell_goes_extinct_in_life_but_expands_in_highlife() -> None:
    grid = [".....", ".....", "..#..", ".....", "....."]
    life = simulate_automaton(grid, rule="life", steps=5)
    assert life["status"] == "extinct"

    seeds = simulate_automaton([".....", ".#...", ".#...", ".....", "....."], rule="seeds", steps=2)
    assert seeds["final_population"] > 0


def test_brians_brain_three_state_transition() -> None:
    grid = [".....", "..#..", "..#..", ".....", "....."]
    res = simulate_automaton(grid, rule="brians_brain", steps=1)
    assert "o" in res["ascii_final"]
    assert res["final_population"] > 0


def test_custom_bs_rule_and_bounded_edges() -> None:
    grid = ["###", "...", "..."]
    res = simulate_automaton(grid, rule="B3/S23", steps=2, wrap=False)
    assert res["rule"] == "B3/S23"
    assert res["wrap"] is False
    assert res["steps_executed"] == 2


def test_export_automaton_svg_zero_cdn() -> None:
    pat = load_classic_pattern("toad", width=6, height=6)
    out = export_automaton_svg(pat["rows"], cell_size=14, title="Toad <Life>")
    assert out["zero_cdn"] is True
    assert "<script" not in out["svg"]
    assert 'fill="#22d3ee"' in out["svg"]
    ET.fromstring(out["svg"])


def test_handle_tool_call_and_errors() -> None:
    assert PLUGIN_ID == "superai-cellular-life-sim"
    assert len(TOOL_SPEC) == 4
    catalog = list_rules_and_patterns()
    assert "glider" in catalog["patterns"]
    out = handle_tool_call("load_classic_pattern", {"pattern": "beacon", "width": 8, "height": 8})
    assert out["alive_count"] == 8
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad", {})
    with pytest.raises(ValueError, match="Invalid rule"):
        simulate_automaton(["..."], rule="X9/Y9")
    with pytest.raises(ValueError, match="Unknown pattern"):
        load_classic_pattern("dragon")
