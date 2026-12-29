"""Tests for plugin-slo-report plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import plugin_slo_report as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

FLEET = [
    {"id": "superai-rock", "total": 10000, "errors": 2, "timeouts": 1, "p99_ms": 120},
    {"id": "superai-flaky", "total": 1000, "errors": 40, "timeouts": 15, "p99_ms": 1200},
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-plugin-slo-report"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_compute_availability_sli() -> None:
    ok = mod.compute_availability_sli(10000, errors=5, timeouts=2, target_pct=99.9)
    assert ok["availability_pct"] == 99.93
    assert ok["meets_target"] is True
    assert ok["nines"] >= 3.0


def test_compute_error_budget_burn() -> None:
    healthy = mod.compute_error_budget_burn(10000, errors=2, target_pct=99.9, elapsed_fraction=0.5)
    assert healthy["alert"] == "healthy"
    assert healthy["remaining_pct"] == 80.0

    exhausted = mod.compute_error_budget_burn(1000, errors=10, target_pct=99.9, elapsed_fraction=0.5)
    assert exhausted["alert"] == "exhausted"


def test_evaluate_plugin_reliability_tiers() -> None:
    good = mod.evaluate_plugin_reliability(FLEET[0])
    assert good["tier"] == "tier_1"
    assert good["p99_within_budget"] is True

    bad = mod.evaluate_plugin_reliability(FLEET[1])
    assert bad["tier"] == "at_risk"
    assert bad["p99_within_budget"] is False


def test_rank_fleet_and_scorecard() -> None:
    ranked = mod.rank_fleet_reliability(FLEET)
    assert ranked["fleet_size"] == 2
    assert ranked["sla_breaches"] == 1
    assert ranked["ranked"][0]["plugin_id"] == "superai-rock"

    card = mod.render_slo_scorecard(FLEET, title="Q4 SLO")
    assert "# Q4 SLO" in card["markdown"]
    assert "`superai-rock`" in card["markdown"]


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("compute_availability_sli", {"total": 100, "errors": 0})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "compute_availability_sli"

    assert mod.handle_tool("compute_availability_sli", {"total": 0, "errors": 0})["ok"] is False
    assert mod.handle_tool("compute_error_budget_burn", {"total": 100, "errors": 1, "target_pct": 100.0})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "compute_availability_sli", "--args", json.dumps({"total": 1000, "errors": 0})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["availability_pct"] == 100.0

    assert mod.main(["--tool", "compute_availability_sli", "--args", "{bad"]) == 2


def test_availability_zero_errors_caps_nines() -> None:
    res = mod.compute_availability_sli(500, errors=0, timeouts=0)
    assert res["nines"] == 6.0
