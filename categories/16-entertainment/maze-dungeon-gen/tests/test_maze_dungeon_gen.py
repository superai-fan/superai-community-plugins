"""Unit tests for maze-dungeon-gen plugin."""

from __future__ import annotations

import xml.etree.ElementTree as ET

import pytest

from src.maze_dungeon_gen import (
    PLUGIN_ID,
    TOOL_SPEC,
    export_map_svg,
    generate_dungeon,
    generate_maze,
    handle_tool_call,
    solve_grid_path,
)


def test_generate_backtracker_maze_is_solvable_and_deterministic() -> None:
    m1 = generate_maze(width=15, height=11, algorithm="backtracker", seed=42)
    m2 = generate_maze(width=15, height=11, algorithm="backtracker", seed=42)
    assert m1 == m2
    assert m1["solvable"] is True
    assert m1["solution_length"] >= 10
    assert m1["dead_ends"] >= 1
    assert "S" in m1["ascii_solved"] and "E" in m1["ascii_solved"]


def test_generate_prim_maze_rounds_even_dimensions() -> None:
    m = generate_maze(width=14, height=10, algorithm="prim", seed=7)
    assert m["width"] == 15
    assert m["height"] == 11
    assert m["solvable"] is True
    assert m["algorithm"] == "prim"


def test_generate_dungeon_rooms_connected() -> None:
    d = generate_dungeon(width=36, height=22, depth=3, seed=99)
    assert d["room_count"] >= 4
    assert d["solvable"] is True
    assert d["solution_path"][0] == d["start"]
    assert d["solution_path"][-1] == d["goal"]


def test_dungeon_determinism() -> None:
    a = generate_dungeon(width=30, height=20, depth=2, seed=5)
    b = generate_dungeon(width=30, height=20, depth=2, seed=5)
    assert a["rows"] == b["rows"]
    assert a["rooms"] == b["rooms"]


def test_solve_grid_path_shortest_and_blocked() -> None:
    rows = [
        "#####",
        "#...#",
        "#.#.#",
        "#...#",
        "#####",
    ]
    res = solve_grid_path(rows, [1, 1], [3, 3])
    assert res["solvable"] is True
    assert res["distance"] == 4

    blocked = [
        "#####",
        "#.#.#",
        "#####",
    ]
    bres = solve_grid_path(blocked, [1, 1], [1, 3])
    assert bres["solvable"] is False
    assert bres["path"] == []


def test_export_map_svg_valid_xml_zero_cdn() -> None:
    m = generate_maze(width=11, height=9, seed=3)
    out = export_map_svg(m, cell_size=12, show_path=True, title="Test <Maze>")
    assert out["zero_cdn"] is True
    assert "<script" not in out["svg"]
    assert "href=" not in out["svg"]
    assert "cdn." not in out["svg"]
    assert "<polyline " in out["svg"]
    ET.fromstring(out["svg"])


def test_export_map_svg_without_path() -> None:
    d = generate_dungeon(width=28, height=18, depth=2, seed=11)
    out = export_map_svg(d, cell_size=10, show_path=False)
    assert "<polyline " not in out["svg"]
    assert "<circle " in out["svg"]
    ET.fromstring(out["svg"])


def test_handle_tool_call_and_validation_errors() -> None:
    assert PLUGIN_ID == "superai-maze-dungeon-gen"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("generate_maze", {"width": 9, "height": 9, "seed": 1})
    assert out["solvable"] is True
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    with pytest.raises(ValueError, match="Unsupported algorithm"):
        generate_maze(algorithm="dfs_bad")
    with pytest.raises(ValueError, match="out of bounds"):
        solve_grid_path(["...", "..."], [0, 0], [5, 5])
    with pytest.raises(ValueError, match="depth"):
        generate_dungeon(depth=9)
