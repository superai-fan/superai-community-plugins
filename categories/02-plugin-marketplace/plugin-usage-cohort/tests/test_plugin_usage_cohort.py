"""Tests for plugin-usage-cohort plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import plugin_usage_cohort as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

COHORTS = [
    {"cohort": "2026-W48", "size": 100, "retained": {"d1": 60, "d7": 40, "d30": 20}},
    {"cohort": "2026-W49", "size": 200, "retained": {"d1": 140, "d7": 100, "d30": None}},
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-plugin-usage-cohort"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_compute_retention_matrix() -> None:
    res = mod.compute_retention_matrix(COHORTS)
    assert res["cohort_count"] == 2
    assert res["weighted_averages"]["d1"] == 66.67
    assert res["weighted_averages"]["d7"] == 46.67
    assert res["weighted_averages"]["d30"] == 20.0


def test_compute_stickiness_tiers() -> None:
    strong = mod.compute_stickiness(350, 1000, wau=700, prev_dau_mau=0.30)
    assert strong["health"] == "strong"
    assert strong["wau_mau"] == 0.7
    assert strong["delta_dau_mau"] == 0.05

    weak = mod.compute_stickiness(100, 1000)
    assert weak["health"] == "weak"


def test_analyze_activation_funnel() -> None:
    steps = [
        {"step": "viewed", "count": 1000},
        {"step": "installed", "count": 400},
        {"step": "first_call", "count": 300},
        {"step": "retained_7d", "count": 150},
    ]
    res = mod.analyze_activation_funnel(steps)
    assert res["overall_conversion_pct"] == 15.0
    assert res["biggest_leak_step"] == "installed"
    assert res["biggest_leak_drop_pct"] == 60.0


def test_rank_churn_risk() -> None:
    plugins = [
        {"id": "healthy", "d7_retention_pct": 55, "d30_retention_pct": 42, "uninstall_rate_pct": 1, "error_rate_pct": 0.5},
        {"id": "at-risk", "d7_retention_pct": 35, "d30_retention_pct": 5, "uninstall_rate_pct": 12, "error_rate_pct": 6},
    ]
    res = mod.rank_churn_risk(plugins)
    assert res["ranked"][0]["plugin_id"] == "at-risk"
    assert res["ranked"][0]["risk_tier"] == "critical"
    assert res["ranked"][1]["risk_tier"] == "low"


def test_summarize_cohort_report() -> None:
    plugins = [{"id": "demo", "d7_retention_pct": 25, "d30_retention_pct": 10, "uninstall_rate_pct": 5, "error_rate_pct": 2}]
    res = mod.summarize_cohort_report(COHORTS, dau=320, mau=1000, plugins=plugins, title="Weekly Report")
    assert "# Weekly Report" in res["markdown"]
    assert "32.0%" in res["markdown"]
    assert "`demo`" in res["markdown"]


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("compute_stickiness", {"dau": 200, "mau": 1000})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "compute_stickiness"

    assert mod.handle_tool("compute_stickiness", {"dau": 2000, "mau": 1000})["ok"] is False
    assert mod.handle_tool("analyze_activation_funnel", {"steps": [{"step": "only", "count": 1}]})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "compute_stickiness", "--args", json.dumps({"dau": 300, "mau": 1000})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["health"] == "strong"

    assert mod.main(["--tool", "compute_stickiness", "--args", "{bad"]) == 2
