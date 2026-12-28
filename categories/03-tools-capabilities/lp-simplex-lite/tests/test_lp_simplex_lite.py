"""Tests for lp-simplex-lite plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import lp_simplex_lite as mod


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-lp-simplex-lite"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_solve_lp_maximize_classic() -> None:
    # max 3x + 5y s.t. x<=4, 2y<=12, 3x+2y<=18 -> opt (2,6), obj=36
    cons = [
        {"name": "cap_a", "a": [1, 0], "op": "<=", "b": 4},
        {"name": "cap_b", "a": [0, 2], "op": "<=", "b": 12},
        {"name": "cap_c", "a": [3, 2], "op": "<=", "b": 18},
    ]
    res = mod.solve_lp("max", [3, 5], cons, var_names=["x", "y"])
    assert res["status"] == "optimal"
    assert abs(res["objective"] - 36.0) < 1e-6
    assert abs(res["solution"]["x"] - 2.0) < 1e-6
    assert abs(res["solution"]["y"] - 6.0) < 1e-6


def test_solve_lp_minimize_with_ge_and_eq() -> None:
    cons = [
        {"a": [1, 1], "op": "=", "b": 5},
        {"a": [2, 1], "op": ">=", "b": 6},
    ]
    res = mod.solve_lp("min", [4, 2], cons)
    assert res["status"] == "optimal"
    assert abs(res["objective"] - 12.0) < 1e-6


def test_infeasible_and_unbounded() -> None:
    inf = mod.solve_lp("max", [1, 1], [{"a": [1, 1], "op": "<=", "b": 2}, {"a": [1, 1], "op": ">=", "b": 5}])
    assert inf["status"] == "infeasible"

    unb = mod.solve_lp("max", [1, 1], [{"a": [1, -1], "op": "<=", "b": 1}])
    assert unb["status"] == "unbounded"


def test_check_feasibility_and_duality() -> None:
    cons = [{"a": [1, 0], "op": "<=", "b": 4}, {"a": [0, 2], "op": "<=", "b": 12}, {"a": [3, 2], "op": "<=", "b": 18}]
    ok = mod.check_feasibility(cons, [2, 6], c=[3, 5])
    assert ok["feasible"] is True and ok["objective"] == 36.0
    bad = mod.check_feasibility(cons, [5, 0])
    assert bad["feasible"] is False

    dual = mod.verify_duality("max", [3, 5], cons)
    assert dual["dual_verified"] is True


def test_sensitivity_sweep_and_blend() -> None:
    cons = [{"a": [1, 0], "op": "<=", "b": 4}, {"a": [0, 2], "op": "<=", "b": 12}, {"a": [3, 2], "op": "<=", "b": 18}]
    sw = mod.sensitivity_sweep("max", [3, 5], cons, constraint_index=2, deltas=[-2, 0, 2])
    assert sw["points"][0]["objective"] < sw["points"][1]["objective"] < sw["points"][2]["objective"]

    blend = mod.solve_blend_problem(
        products=[{"name": "P1", "value": 3, "usage": {"labor": 1}}, {"name": "P2", "value": 5, "usage": {"labor": 2}}],
        resources=[{"name": "labor", "limit": 10}],
    )
    assert blend["status"] == "optimal"
    assert abs(blend["objective"] - 30.0) < 1e-6


def test_error_handling_and_envelope() -> None:
    assert mod.handle_tool("solve_lp", {"sense": "mid", "c": [1], "constraints": [{"a": [1], "b": 1}]})["ok"] is False
    assert mod.handle_tool("solve_lp", {"sense": "max", "c": [1, 2], "constraints": [{"a": [1], "b": 1}]})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    ok = mod.handle_tool("solve_lp", {"sense": "max", "c": [1], "constraints": [{"a": [1], "op": "<=", "b": 5}]})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "solve_lp"


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"sense": "max", "c": [2], "constraints": [{"a": [1], "op": "<=", "b": 3}]})
    assert mod.main(["--tool", "solve_lp", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["objective"] == 6.0
