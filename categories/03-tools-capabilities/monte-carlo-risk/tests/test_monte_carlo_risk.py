"""Tests for superai-monte-carlo-risk."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-monte-carlo-risk"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/monte-carlo-risk")
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 4


def test_sample_distribution_reproducible_normal() -> None:
    r1 = handle_tool("sample_distribution", {"distribution": "normal", "params": {"mu": 10, "sigma": 2}, "trials": 3000, "seed": 99})
    r2 = handle_tool("sample_distribution", {"distribution": "normal", "params": {"mu": 10, "sigma": 2}, "trials": 3000, "seed": 99})
    assert r1["ok"] and r2["ok"]
    assert r1["result"]["mean"] == r2["result"]["mean"]
    assert abs(r1["result"]["mean"] - 10.0) < 0.2
    assert abs(r1["result"]["std"] - 2.0) < 0.2


def test_sample_triangular_pert_poisson_uniform() -> None:
    for dist, params in [
        ("triangular", {"low": 1, "mode": 3, "high": 7}),
        ("pert", {"low": 2, "mode": 4, "high": 10}),
        ("poisson", {"lam": 5}),
        ("uniform", {"low": 0, "high": 10}),
        ("lognormal", {"mu": 0.0, "sigma": 0.3}),
    ]:
        res = handle_tool("sample_distribution", {"distribution": dist, "params": params, "trials": 500, "seed": 7})
        assert res["ok"] is True
        assert res["result"]["n"] == 500


def test_simulate_var_cvar_ordering() -> None:
    res = handle_tool(
        "simulate_var_cvar",
        {"initial_value": 1000, "mu": 0.05, "sigma": 0.25, "steps": 6, "dt": 1 / 6, "confidence": 0.95, "trials": 4000, "seed": 12},
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["cvar"] >= data["var"]
    assert 0.0 <= data["prob_loss"] <= 1.0
    assert len(data["fan"]) == 6
    assert data["fan"][-1]["p5"] < data["fan"][-1]["p50"] < data["fan"][-1]["p95"]


def test_tornado_sensitivity_additive() -> None:
    factors = [
        {"name": "small", "low": 0, "base": 1, "high": 2, "weight": 1},
        {"name": "big", "low": 0, "base": 5, "high": 10, "weight": 3},
    ]
    res = handle_tool("tornado_sensitivity", {"mode": "additive", "base_constant": 10, "factors": factors})
    assert res["ok"] is True
    ranked = res["result"]["ranked_factors"]
    assert ranked[0]["name"] == "big"
    assert ranked[0]["swing"] == pytest.approx(30.0)


def test_tornado_sensitivity_multiplicative() -> None:
    factors = [
        {"name": "price", "low": 8, "base": 10, "high": 12},
        {"name": "volume", "low": 90, "base": 100, "high": 110},
    ]
    res = handle_tool("tornado_sensitivity", {"mode": "multiplicative", "factors": factors})
    assert res["ok"] is True
    assert res["result"]["base_output"] == pytest.approx(1000.0)
    assert res["result"]["ranked_factors"][0]["name"] == "price"


def test_project_pert_schedule() -> None:
    tasks = [
        {"name": "design", "low": 2, "mode": 4, "high": 8},
        {"name": "build", "low": 6, "mode": 10, "high": 18},
    ]
    res = handle_tool("project_pert_schedule", {"tasks": tasks, "target": 18, "trials": 3000, "seed": 5})
    assert res["ok"] is True
    data = res["result"]
    assert abs(data["simulated_mean"] - data["analytical_expected"]) < 0.3
    assert data["p50"] <= data["p80"] <= data["p90"] <= data["p95"]
    assert 0.5 < data["target_hit_probability"] < 1.0


def test_error_handling_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("sample_distribution", {"distribution": "beta_weird", "params": {}})["ok"] is False
    assert handle_tool("simulate_var_cvar", {"confidence": 0.4})["ok"] is False
    assert handle_tool("project_pert_schedule", {"tasks": [{"low": 5, "mode": 3, "high": 8}]})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "tornado_sensitivity", "--args", '{"factors":[{"name":"x","low":1,"base":2,"high":5}]}'])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["ranked_factors"][0]["swing"] == pytest.approx(4.0)
    assert main(["--tool", "sample_distribution", "--args", "{bad"]) == 1
