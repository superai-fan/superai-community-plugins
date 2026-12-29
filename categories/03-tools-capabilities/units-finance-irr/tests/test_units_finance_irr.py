"""Tests for superai-units-finance-irr."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-units-finance-irr"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/units-finance-irr")
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_npv_and_irr() -> None:
    cfs = [-1000, 400, 400, 400]
    res = handle_tool("npv_irr", {"cashflows": cfs, "discount_rate": 0.1})
    assert res["ok"] is True
    data = res["result"]
    assert data["npv"] == pytest.approx(-5.259204, abs=1e-4)
    assert data["irr"] == pytest.approx(0.097010, abs=1e-4)
    assert data["payback_period"] == pytest.approx(2.5)


def test_xirr_one_year_exact() -> None:
    cfs = [
        {"date": "2026-01-01", "amount": -1000},
        {"date": "2027-01-01", "amount": 1100},
    ]
    res = handle_tool("xirr_calc", {"cashflows": cfs, "discount_rate": 0.1})
    assert res["ok"] is True
    assert res["result"]["xnpv"] == pytest.approx(0.0, abs=1e-4)
    assert res["result"]["xirr"] == pytest.approx(0.1, abs=1e-4)


def test_portfolio_risk_from_curve() -> None:
    curve = [100, 110, 99, 108, 121]
    res = handle_tool("portfolio_risk", {"equity_curve": curve, "periods_per_year": 4, "risk_free_rate": 0.0})
    assert res["ok"] is True
    data = res["result"]
    assert data["total_return"] == pytest.approx(0.21)
    assert data["cagr"] == pytest.approx(0.21)
    assert data["max_drawdown"] == pytest.approx(0.10)
    assert data["max_drawdown_peak_idx"] == 1
    assert data["max_drawdown_trough_idx"] == 2
    assert data["sharpe_ratio"] is not None


def test_kelly_discrete_and_continuous() -> None:
    disc = handle_tool("kelly_fraction", {"mode": "discrete", "win_prob": 0.6, "win_odds": 1.0})
    assert disc["ok"] is True
    assert disc["result"]["full_kelly"] == pytest.approx(0.2)
    assert disc["result"]["half_kelly"] == pytest.approx(0.1)

    cont = handle_tool("kelly_fraction", {"mode": "continuous", "excess_return": 0.08, "variance": 0.04})
    assert cont["ok"] is True
    assert cont["result"]["full_kelly"] == pytest.approx(2.0)


def test_bond_metrics_par_and_ytm_roundtrip() -> None:
    par = handle_tool("bond_metrics", {"face_value": 1000, "coupon_rate": 0.06, "years": 5, "freq": 2, "ytm": 0.06})
    assert par["ok"] is True
    assert par["result"]["price"] == pytest.approx(1000.0, abs=1e-4)
    assert par["result"]["macaulay_duration"] < 5.0
    assert par["result"]["modified_duration"] < par["result"]["macaulay_duration"]

    inv = handle_tool("bond_metrics", {"face_value": 1000, "coupon_rate": 0.06, "years": 5, "freq": 2, "price": 950.0})
    assert inv["ok"] is True
    assert inv["result"]["ytm"] > 0.06


def test_npv_all_positive_has_no_irr() -> None:
    res = handle_tool("npv_irr", {"cashflows": [100, 200, 300], "discount_rate": 0.05})
    assert res["ok"] is True
    assert res["result"]["irr"] is None
    assert res["result"]["npv"] > 500


def test_error_handling_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("npv_irr", {"cashflows": [-100], "discount_rate": 0.1})["ok"] is False
    assert handle_tool("kelly_fraction", {"mode": "discrete", "win_prob": 1.5, "win_odds": 1.0})["ok"] is False
    assert handle_tool("bond_metrics", {"coupon_rate": 0.05, "years": 3})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = main(["--tool", "kelly_fraction", "--args", '{"win_prob":0.55,"win_odds":1.0}'])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["full_kelly"] == pytest.approx(0.1)
    assert main(["--tool", "npv_irr", "--args", "{bad"]) == 1
