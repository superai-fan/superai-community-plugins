"""Tests for superai-simplex-integer."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

PLUGIN_DIR = Path(__file__).resolve().parent.parent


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
    assert manifest["id"] == PLUGIN_ID == "superai-simplex-integer"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/simplex-integer")
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 3


def test_solve_ilp_classic_maximize() -> None:
    # LP optimum is (3.75, 1.25) -> 23.75; integer optimum is (3, 2) -> 23
    prob = {
        "sense": "maximize",
        "c": [5, 4],
        "constraints": [{"a": [1, 1], "op": "<=", "b": 5}, {"a": [10, 6], "op": "<=", "b": 45}],
        "int_vars": [0, 1],
    }
    rel = handle_tool("solve_relaxation", prob)["result"]
    assert rel["is_integral"] is False
    assert rel["objective"] == pytest.approx(23.75, abs=1e-5)

    res = handle_tool("solve_ilp", prob)
    assert res["ok"] is True
    data = res["result"]
    assert data["status"] == "optimal"
    assert data["objective"] == pytest.approx(23.0)
    assert data["x"] == [3, 2]
    assert data["nodes_explored"] >= 2


def test_solve_binary_knapsack_mip() -> None:
    prob = {
        "sense": "maximize",
        "c": [4, 5, 7, 1],
        "constraints": [{"a": [3, 4, 5, 1], "op": "<=", "b": 7}],
        "binary_vars": [0, 1, 2, 3],
        "int_vars": [],
    }
    res = handle_tool("solve_ilp", prob)
    assert res["ok"] is True
    assert res["result"]["objective"] == pytest.approx(9.0)
    assert res["result"]["x"] == [1, 1, 0, 0]


def test_solve_ilp_minimize_covering() -> None:
    prob = {
        "sense": "minimize",
        "c": [2, 3],
        "constraints": [{"a": [1, 1], "op": ">=", "b": 3}, {"a": [2, 1], "op": ">=", "b": 4}],
        "int_vars": [0, 1],
    }
    res = handle_tool("solve_ilp", prob)
    assert res["ok"] is True
    assert res["result"]["status"] == "optimal"
    assert res["result"]["objective"] == pytest.approx(6.0)
    assert res["result"]["x"] == [3, 0]


def test_solve_ilp_infeasible() -> None:
    prob = {
        "sense": "maximize",
        "c": [1, 1],
        "constraints": [{"a": [1, 1], "op": "<=", "b": 1}, {"a": [1, 1], "op": ">=", "b": 3}],
    }
    res = handle_tool("solve_ilp", prob)
    assert res["ok"] is True
    assert res["result"]["status"] == "infeasible"


def test_verify_solution_checks_constraints_and_integrality() -> None:
    prob = {
        "c": [5, 4],
        "constraints": [{"a": [1, 1], "op": "<=", "b": 5}],
        "int_vars": [0, 1],
    }
    good = handle_tool("verify_solution", {**prob, "x": [3, 2]})
    assert good["result"]["feasible"] is True
    assert good["result"]["objective"] == pytest.approx(23.0)

    bad = handle_tool("verify_solution", {**prob, "x": [3.5, 2.5]})
    assert bad["result"]["feasible"] is False
    assert bad["result"]["violation_count"] == 3


def test_already_integral_root() -> None:
    prob = {"sense": "maximize", "c": [3, 2], "constraints": [{"a": [1, 0], "op": "<=", "b": 4}, {"a": [0, 1], "op": "<=", "b": 3}]}
    res = handle_tool("solve_ilp", prob)
    assert res["result"]["objective"] == pytest.approx(18.0)
    assert res["result"]["nodes_explored"] == 1


def test_error_handling_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("solve_ilp", {"c": [], "constraints": []})["ok"] is False
    assert handle_tool("solve_ilp", {"sense": "bad", "c": [1], "constraints": []})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 3

    rc = main(["--tool", "solve_ilp", "--args", '{"c":[2,1],"constraints":[{"a":[1,1],"op":"<=","b":3}]}'])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["objective"] == pytest.approx(6.0)
    assert main(["--tool", "solve_ilp", "--args", "{bad"]) == 1
