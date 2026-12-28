"""Tests for superai-ode-stiff-solver."""

from __future__ import annotations

import json
import math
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
    assert manifest["id"] == PLUGIN_ID == "superai-ode-stiff-solver"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/ode-stiff-solver")
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 4


def test_compare_methods_stiff_blowup_vs_implicit() -> None:
    mat = [[-1000.0, 0.0], [0.0, -1.0]]
    res = handle_tool("compare_methods", {"matrix": mat, "y0": [1.0, 1.0], "dt": 0.05, "steps": 20})
    assert res["ok"] is True
    comp = res["result"]["comparison"]
    assert comp["forward_euler"]["stable_bounded"] is False
    assert comp["backward_euler"]["stable_bounded"] is True
    assert comp["trapezoidal"]["stable_bounded"] is True
    assert comp["backward_euler"]["final_y"][1] == pytest.approx(math.exp(-1.0), abs=0.02)


def test_analyze_stability_stiff_2x2() -> None:
    res = handle_tool("analyze_stability", {"jacobian": [[-1000.0, 0.0], [0.0, -1.0]]})
    assert res["ok"] is True
    data = res["result"]
    assert data["asymptotically_stable"] is True
    assert data["is_stiff"] is True
    assert data["stiffness_ratio"] == pytest.approx(1000.0)
    assert data["forward_euler_dt_max"] == pytest.approx(0.002)


def test_analyze_stability_complex_oscillator() -> None:
    res = handle_tool("analyze_stability", {"jacobian": [[-0.2, 2.0], [-2.0, -0.2]]})
    assert res["ok"] is True
    assert res["result"]["asymptotically_stable"] is True
    assert abs(res["result"]["eigenvalues_imag"][0]) == pytest.approx(2.0)


def test_solve_nonlinear_vanderpol() -> None:
    res = handle_tool("solve_nonlinear_stiff", {"preset": "vanderpol", "mu": 5.0, "dt": 0.05, "steps": 30})
    assert res["ok"] is True
    assert res["result"]["total_newton_iterations"] > 0
    assert all(math.isfinite(v) for v in res["result"]["final_y"])


def test_solve_nonlinear_logistic_converges_to_one() -> None:
    res = handle_tool("solve_nonlinear_stiff", {"preset": "logistic_stiff", "mu": 10.0, "y0": [0.1], "dt": 0.1, "steps": 20})
    assert res["ok"] is True
    assert res["result"]["final_y"][0] == pytest.approx(1.0, abs=1e-4)


def test_solve_stiff_linear_with_bias_equilibrium() -> None:
    # y' = -10 y + 50 -> equilibrium y = 5
    res = handle_tool("solve_stiff_linear", {"matrix": [[-10.0]], "bias": [50.0], "y0": [0.0], "dt": 0.5, "steps": 15})
    assert res["ok"] is True
    assert res["result"]["final_y"][0] == pytest.approx(5.0, abs=1e-4)


def test_error_handling_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("solve_stiff_linear", {"matrix": [[-1]], "y0": [1, 2]})["ok"] is False
    assert handle_tool("solve_nonlinear_stiff", {"preset": "unknown"})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "analyze_stability", "--args", '{"jacobian":[[-500,0],[0,-2]]}'])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["stiffness_ratio"] == pytest.approx(250.0)
    assert main(["--tool", "analyze_stability", "--args", "{bad"]) == 1
