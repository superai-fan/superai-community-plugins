"""Tests for superai-genetic-tsp-opt."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

PLUGIN_DIR = Path(__file__).resolve().parent.parent

RECT = [[0, 0], [4, 0], [4, 3], [0, 3]]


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
    assert manifest["id"] == PLUGIN_ID == "superai-genetic-tsp-opt"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/genetic-tsp-opt")
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 4


def test_solve_tsp_all_methods_rectangle() -> None:
    for method in ("nearest_neighbor", "two_opt", "simulated_annealing", "genetic"):
        res = handle_tool("solve_tsp", {"points": RECT, "method": method, "seed": 7, "generations": 40})
        assert res["ok"] is True
        assert res["result"]["length"] == pytest.approx(14.0, abs=1e-5)
        assert len(res["result"]["tour"]) == 4


def test_compare_solvers_improves_or_ties_nn() -> None:
    pts = [[0, 0], [5, 0], [2, 3], [6, 4], [1, 5], [4, 6], [7, 2], [3, 1]]
    res = handle_tool("compare_solvers", {"points": pts, "seed": 11})
    assert res["ok"] is True
    comp = res["result"]["comparison"]
    assert comp["two_opt"]["length"] <= comp["nearest_neighbor"]["length"] + 1e-6


def test_evaluate_tour_valid_and_invalid() -> None:
    good = handle_tool("evaluate_tour", {"points": RECT, "tour": [0, 1, 2, 3]})
    assert good["ok"] is True
    assert good["result"]["valid"] is True
    assert good["result"]["length"] == pytest.approx(14.0)

    bad = handle_tool("evaluate_tour", {"points": RECT, "tour": [0, 1, 1, 3]})
    assert bad["result"]["valid"] is False


def test_solve_vrp_savings_capacity_respected() -> None:
    pts = [[0, 0], [1, 0], [2, 0], [0, 2], [0, 3]]
    demands = [0, 4, 4, 5, 5]
    res = handle_tool("solve_vrp_savings", {"points": pts, "demands": demands, "vehicle_capacity": 10, "depot": 0})
    assert res["ok"] is True
    data = res["result"]
    assert data["vehicle_count"] == 2
    assert all(r["load"] <= 10.0 for r in data["routes"])


def test_distance_matrix_input() -> None:
    mat = [[0, 1, 5], [1, 0, 2], [5, 2, 0]]
    res = handle_tool("solve_tsp", {"distance_matrix": mat, "method": "two_opt"})
    assert res["ok"] is True
    assert res["result"]["length"] == pytest.approx(8.0)


def test_genetic_reproducible_seed() -> None:
    pts = [[0, 0], [3, 1], [6, 0], [5, 4], [2, 5], [1, 2], [4, 2]]
    r1 = handle_tool("solve_tsp", {"points": pts, "method": "genetic", "seed": 99, "generations": 30})
    r2 = handle_tool("solve_tsp", {"points": pts, "method": "genetic", "seed": 99, "generations": 30})
    assert r1["result"]["tour"] == r2["result"]["tour"]
    assert r1["result"]["length"] == r2["result"]["length"]


def test_error_handling_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("solve_tsp", {"points": [[0, 0]]})["ok"] is False
    assert handle_tool("solve_vrp_savings", {"points": RECT, "demands": [0, 20, 1, 1], "vehicle_capacity": 5})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "solve_tsp", "--args", '{"points":[[0,0],[4,0],[4,3],[0,3]],"method":"two_opt"}'])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["length"] == pytest.approx(14.0)
    assert main(["--tool", "solve_tsp", "--args", "{bad"]) == 1
