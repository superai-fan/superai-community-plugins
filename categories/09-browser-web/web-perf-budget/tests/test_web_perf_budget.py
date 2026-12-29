"""Tests for web-perf-budget plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import web_perf_budget as mod


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-web-perf-budget"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_evaluate_cwv_good_and_poor() -> None:
    good = mod.evaluate_cwv({"lcp_ms": 1800, "inp_ms": 120, "cls": 0.04, "ttfb_ms": 400})
    assert good["overall_rating"] == "good"
    assert good["overall_score"] >= 90

    poor = mod.evaluate_cwv({"lcp_ms": 4500, "inp_ms": 250, "cls": 0.30}, device="mobile")
    assert poor["overall_rating"] == "poor"
    assert poor["poor_count"] == 2
    assert poor["metrics"]["lcp_ms"]["advice"] is not None


def test_check_asset_budget_detects_overage_and_warn() -> None:
    res = mod.check_asset_budget(
        {
            "document_bytes": 30_000,
            "script_bytes": 420_000,
            "stylesheet_bytes": 90_000,
            "image_bytes": 200_000,
            "total_requests": 40,
        },
        preset="webapp",
    )
    assert res["verdict"] == "fail"
    assert "script_bytes" in res["failed_metrics"]
    assert "stylesheet_bytes" in res["warned_metrics"]


def test_evaluate_perf_gate_returns_top_three_levers() -> None:
    gate = mod.evaluate_perf_gate(
        metrics={"lcp_ms": 4200, "inp_ms": 380, "cls": 0.05, "ttfb_ms": 950},
        assets={"script_bytes": 500_000, "image_bytes": 900_000, "total_requests": 80},
        device="mobile",
        preset="webapp",
    )
    assert gate["gate"] == "fail"
    assert len(gate["top_levers"]) == 3
    assert gate["grade"] in ("C", "D", "F")


def test_diff_budget_baseline_flags_regressions() -> None:
    diff = mod.diff_budget_baseline(
        baseline={"lcp_ms": 2000, "script_bytes": 200_000, "cls": 0.05},
        candidate={"lcp_ms": 2600, "script_bytes": 160_000, "cls": 0.05},
        regression_threshold_pct=10.0,
    )
    assert diff["verdict"] == "regressed"
    assert diff["regressed_metrics"] == ["lcp_ms"]
    assert diff["improved_metrics"] == ["script_bytes"]


def test_suggest_budget_preset_scaling() -> None:
    mob = mod.suggest_budget_preset("docs", "mobile_4g")
    desk = mod.suggest_budget_preset("docs", "desktop_fiber")
    assert desk["asset_budget"]["script_bytes"] > mob["asset_budget"]["script_bytes"]
    assert desk["cwv_good_targets"]["lcp_ms"] < mob["cwv_good_targets"]["lcp_ms"]


def test_clean_gate_passes() -> None:
    gate = mod.evaluate_perf_gate(
        metrics={"lcp_ms": 1500, "inp_ms": 100, "cls": 0.02, "ttfb_ms": 300},
        assets={"document_bytes": 20_000, "script_bytes": 80_000, "image_bytes": 100_000, "total_requests": 15},
        preset="docs",
    )
    assert gate["gate"] == "pass"
    assert gate["grade"] == "A"
    assert gate["top_levers"] == []


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("evaluate_cwv", {"metrics": {}})["ok"] is False
    assert mod.handle_tool("check_asset_budget", {"assets": {"script_bytes": 10}, "preset": "bad"})["ok"] is False
    assert mod.handle_tool("suggest_budget_preset", {"profile": "unknown"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"metrics": {"lcp_ms": 2000, "cls": 0.05}})
    assert mod.main(["--tool", "evaluate_cwv", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["overall_rating"] == "good"
