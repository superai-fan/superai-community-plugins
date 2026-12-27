"""Tests for superai-dijkstra-astar-2d."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

PLUGIN_DIR = Path(__file__).resolve().parent.parent

MAZE = [
    [0, 0, 0, 0, 0],
    [0, 1, 1, 1, 0],
    [0, 0, 0, 1, 0],
    [1, 1, 0, 0, 0],
    [0, 0, 0, 1, 0],
]


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_DIR / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id",
        "slug",
        "name_en",
        "name_zh",
        "version",
        "category",
        "execution_mode",
        "compat",
        "license",
        "intent_tags",
        "summary_en",
        "summary_zh",
        "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-dijkstra-astar-2d"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/dijkstra-astar-2d")
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 4


def test_astar_dijkstra_bfs_match_unweighted() -> None:
    res = handle_tool("compare_algorithms", {"grid": MAZE, "start": [0, 0], "goal": [4, 4]})
    assert res["ok"] is True
    comp = res["result"]["comparison"]
    assert comp["astar"]["found"] is True
    assert comp["astar"]["cost"] == comp["dijkstra"]["cost"] == comp["bfs"]["cost"]
    assert comp["astar"]["expanded"] <= comp["dijkstra"]["expanded"]


def test_weighted_terrain_detours_mud() -> None:
    grid = [
        [1, 10, 1],
        [1, 10, 1],
        [1, 1, 1],
    ]
    res = handle_tool("find_path", {"grid": grid, "start": [0, 0], "goal": [0, 2], "weighted": True, "algorithm": "astar"})
    assert res["ok"] is True
    # Detour through bottom row: cost = 1+1+1+1+1+1 = 6 instead of 11
    assert res["result"]["cost"] == pytest.approx(6.0)


def test_diagonal_with_corner_cut_guard() -> None:
    grid = [[0, 1], [1, 0]]
    res = handle_tool("find_path", {"grid": grid, "start": [0, 0], "goal": [1, 1], "allow_diagonal": True})
    assert res["ok"] is True
    assert res["result"]["found"] is False


def test_open_grid_diagonal_octile() -> None:
    grid = [[0, 0, 0], [0, 0, 0], [0, 0, 0]]
    res = handle_tool("find_path", {"grid": grid, "start": [0, 0], "goal": [2, 2], "allow_diagonal": True, "heuristic": "octile"})
    assert res["ok"] is True
    assert res["result"]["steps"] == 2
    assert res["result"]["cost"] == pytest.approx(2.0 * (2.0**0.5), abs=1e-5)


def test_smooth_path_reduces_waypoints() -> None:
    grid = [[0] * 5 for _ in range(5)]
    zigzag = [[0, 0], [0, 1], [1, 1], [1, 2], [2, 2], [2, 3], [3, 3], [4, 4]]
    res = handle_tool("smooth_path", {"grid": grid, "path": zigzag})
    assert res["ok"] is True
    assert res["result"]["smoothed_path"] == [[0, 0], [4, 4]]
    assert res["result"]["reduction_ratio"] > 0.7


def test_render_preview_no_script() -> None:
    path = handle_tool("find_path", {"grid": MAZE, "start": [0, 0], "goal": [4, 4], "include_ascii": True})["result"]["path"]
    res = handle_tool("render_preview", {"grid": MAZE, "path": path, "start": [0, 0], "goal": [4, 4]})
    assert res["ok"] is True
    assert "S" in res["result"]["ascii"] and "G" in res["result"]["ascii"]
    assert "<svg" in res["result"]["svg"]
    assert "<script" not in res["result"]["svg"].lower()


def test_error_handling_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("find_path", {"grid": [[1, 0]], "start": [0, 0], "goal": [0, 1]})["ok"] is False
    assert handle_tool("find_path", {"grid": [[0, 0]], "start": [0, 0], "goal": [5, 5]})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "find_path", "--args", '{"grid":[[0,0],[0,0]],"start":[0,0],"goal":[1,1]}'])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["cost"] == pytest.approx(2.0)
    assert main(["--tool", "find_path", "--args", "{bad"]) == 1
