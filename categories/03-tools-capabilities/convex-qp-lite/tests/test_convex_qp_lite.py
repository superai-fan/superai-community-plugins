"""Tests for superai-convex-qp-lite."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-convex-qp-lite"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/convex-qp-lite")
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 4


def test_qp_pgd_box_constrained() -> None:
    # min (x1 - 1)^2 + (x2 - 2)^2 s.t. 0 <= x <= 1.5 -> (1.0, 1.5)
    res = handle_tool(
        "solve_qp_pgd",
        {"Q": [[2, 0], [0, 2]], "c": [-2, -4], "constraint": "box", "lower": [0, 0], "upper": [1.5, 1.5]},
    )
    assert res["ok"] is True
    assert res["result"]["converged"] is True
    assert res["result"]["x"][0] == pytest.approx(1.0, abs=1e-5)
    assert res["result"]["x"][1] == pytest.approx(1.5, abs=1e-5)


def test_qp_pgd_and_frank_wolfe_simplex_agree() -> None:
    q = [[4.0, 1.0], [1.0, 2.0]]
    c = [-1.0, -0.5]
    pgd = handle_tool("solve_qp_pgd", {"Q": q, "c": c, "constraint": "simplex", "max_iter": 1000})
    fw = handle_tool("solve_qp_frank_wolfe", {"Q": q, "c": c, "max_iter": 500})
    assert pgd["ok"] and fw["ok"]
    assert sum(pgd["result"]["x"]) == pytest.approx(1.0, abs=1e-5)
    assert sum(fw["result"]["x"]) == pytest.approx(1.0, abs=1e-5)
    assert pgd["result"]["objective"] == pytest.approx(fw["result"]["objective"], abs=1e-4)


def test_ridge_regression_exact_line() -> None:
    x = [[1], [2], [3], [4]]
    y = [2, 4, 6, 8]
    res = handle_tool("solve_ridge_lasso", {"X": x, "y": y, "alpha": 0.0, "penalty": "ridge"})
    assert res["ok"] is True
    assert res["result"]["weights"][0] == pytest.approx(2.0, abs=1e-7)
    assert res["result"]["r2"] == pytest.approx(1.0, abs=1e-6)


def test_lasso_produces_sparse_weights() -> None:
    # Feature 0 drives y strongly; feature 1 is irrelevant noise
    x = [[1, 0.1], [2, -0.1], [3, 0.05], [4, -0.05]]
    y = [3, 6, 9, 12]
    res = handle_tool("solve_ridge_lasso", {"X": x, "y": y, "alpha": 0.5, "penalty": "lasso"})
    assert res["ok"] is True
    assert res["result"]["zero_weights"] >= 1
    assert abs(res["result"]["weights"][1]) < 1e-6


def test_check_kkt_optimal_vs_suboptimal() -> None:
    ok = handle_tool("check_kkt", {"Q": [[2, 0], [0, 2]], "c": [-2, -4], "x": [1.0, 2.0], "lower": [0, 0], "upper": [5, 5]})
    assert ok["result"]["is_kkt_optimal"] is True

    bad = handle_tool("check_kkt", {"Q": [[2, 0], [0, 2]], "c": [-2, -4], "x": [0.5, 0.5], "lower": [0, 0], "upper": [5, 5]})
    assert bad["result"]["is_kkt_optimal"] is False


def test_qp_unconstrained() -> None:
    res = handle_tool("solve_qp_pgd", {"Q": [[2, 0], [0, 4]], "c": [-4, 8], "constraint": "unconstrained"})
    assert res["ok"] is True
    assert res["result"]["x"][0] == pytest.approx(2.0, abs=1e-5)
    assert res["result"]["x"][1] == pytest.approx(-2.0, abs=1e-5)


def test_error_handling_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("solve_qp_pgd", {"Q": [[1, 2]], "c": [1, 2]})["ok"] is False
    assert handle_tool("solve_ridge_lasso", {"X": [[1]], "y": [1], "penalty": "elastic"})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "check_kkt", "--args", '{"Q":[[2]],"c":[-4],"x":[2]}'])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["is_kkt_optimal"] is True
    assert main(["--tool", "check_kkt", "--args", "{bad"]) == 1
