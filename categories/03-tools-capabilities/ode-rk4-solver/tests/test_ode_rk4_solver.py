"""Tests for ode-rk4-solver plugin."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import ode_rk4_solver as mod


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-ode-rk4-solver"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_integrate_harmonic_conservation_and_csv() -> None:
    res = mod.integrate_system("harmonic", [1.0, 0.0], t_end=2 * math.pi, dt=0.05, method="rk4", output_format="csv")
    assert res["conservation_drift"] < 1e-5
    assert abs(res["final_state"][0] - 1.0) < 1e-4
    assert "t,x,v" in res["csv"]


def test_compare_integrators_rk4_beats_euler() -> None:
    cmp_res = mod.compare_integrators("harmonic", [1.0, 0.0], t_end=10.0, dt=0.1)
    assert cmp_res["comparison"]["rk4"]["conservation_drift"] < cmp_res["comparison"]["euler"]["conservation_drift"]


def test_integrate_sir_conserves_population() -> None:
    res = mod.integrate_system("sir", [990.0, 10.0, 0.0], t_end=30.0, dt=0.1, method="rk4")
    assert res["conservation_drift"] < 1e-6


def test_integrate_linear_ode_decay() -> None:
    res = mod.integrate_linear_ode([[-1.0, 0.0], [0.0, -2.0]], [1.0, 1.0], t_end=1.0, dt=0.02)
    assert abs(res["final_state"][0] - math.exp(-1.0)) < 1e-5
    assert abs(res["final_state"][1] - math.exp(-2.0)) < 1e-5


def test_detect_equilibrium_and_oscillation() -> None:
    log_res = mod.integrate_system("logistic", [10.0], params={"r": 1.0, "K": 100.0}, t_end=20.0, dt=0.1)
    eq = mod.detect_equilibrium(log_res["trajectory"], tol=0.1)
    assert eq["at_equilibrium"] is True
    assert abs(eq["final_value"] - 100.0) < 0.1

    harm = mod.integrate_system("harmonic", [1.0, 0.0], t_end=20.0, dt=0.1)
    osc = mod.detect_equilibrium(harm["trajectory"], tol=0.05)
    assert osc["at_equilibrium"] is False
    assert osc["peak_count"] >= 2


def test_error_handling_and_envelope() -> None:
    assert mod.handle_tool("integrate_system", {"system": "unknown", "y0": [1], "t_end": 1})["ok"] is False
    assert mod.handle_tool("integrate_system", {"system": "harmonic", "y0": [1], "t_end": 1})["ok"] is False
    assert mod.handle_tool("integrate_system", {"system": "exponential", "y0": [1], "t_end": 1, "dt": -0.1})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    ok = mod.handle_tool("list_systems", {})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "list_systems"
    assert ok["result"]["count"] == 6


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"system": "exponential", "y0": [1.0], "t_end": 1.0, "dt": 0.05, "params": {"k": 1.0}})
    assert mod.main(["--tool", "integrate_system", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert abs(out["result"]["final_state"][0] - math.e) < 1e-4
