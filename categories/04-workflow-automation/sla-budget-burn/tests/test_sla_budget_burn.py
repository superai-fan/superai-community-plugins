"""Tests for superai-sla-budget-burn."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import sla_budget_burn as mod  # noqa: E402


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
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
    assert manifest["id"] == "superai-sla-budget-burn"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert "superai.fan" in manifest["homepage"]
    assert manifest["homepage"].endswith("/plugins/" + manifest["slug"])
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_compute_error_budget() -> None:
    res = mod.handle_tool(
        "compute_error_budget",
        {"slo_target": 0.999, "window_days": 30, "total_requests": 1000000, "consumed_errors": 250},
    )
    assert res["ok"] is True
    data = res["result"]
    assert abs(data["allowed_downtime_minutes"] - 43.2) < 0.05
    assert data["allowed_errors"] == 1000.0
    assert data["remaining_budget_pct"] == 75.0


def test_evaluate_burn_alerts_multi_window() -> None:
    res = mod.handle_tool(
        "evaluate_burn_alerts",
        {
            "slo_target": 0.999,
            "window_error_rates": {"5m": 0.02, "30m": 0.008, "1h": 0.016, "6h": 0.007, "3d": 0.0005},
        },
    )
    assert res["ok"] is True
    data = res["result"]
    assert "fast_page_1h" in data["page_firing"]
    assert "medium_page_6h" in data["page_firing"]
    assert data["ticket_firing"] == []

    # Recovered 5m/30m short windows suppress page alerts while 6h/3d remain elevated (ticket fires).
    quiet = mod.handle_tool(
        "evaluate_burn_alerts",
        {"slo_target": 0.999, "window_error_rates": {"5m": 0.0, "30m": 0.0, "1h": 0.02, "6h": 0.01, "3d": 0.002}},
    )
    assert quiet["ok"] is True
    assert quiet["result"]["page_firing"] == []
    assert "slow_ticket_3d" in quiet["result"]["ticket_firing"]


def test_estimate_exhaustion_eta() -> None:
    res = mod.handle_tool(
        "estimate_exhaustion_eta",
        {"slo_target": 0.999, "window_days": 30, "remaining_budget_pct": 50.0, "current_error_rate": 0.015},
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["burn_rate"] == 15.0
    assert data["eta_hours"] == 24.0
    assert data["status"] == "elevated"

    zero = mod.handle_tool(
        "estimate_exhaustion_eta",
        {"slo_target": 0.999, "window_days": 30, "remaining_budget_pct": 50.0, "current_error_rate": 0.0},
    )
    assert zero["result"]["eta_hours"] is None
    assert zero["result"]["status"] == "stable_no_burn"


def test_evaluate_freeze_gate() -> None:
    assert mod.handle_tool("evaluate_freeze_gate", {"remaining_budget_pct": 60.0})["result"]["decision"] == "ship"
    assert mod.handle_tool("evaluate_freeze_gate", {"remaining_budget_pct": 15.0})["result"]["decision"] == "canary_only"
    frozen = mod.handle_tool("evaluate_freeze_gate", {"remaining_budget_pct": -5.0, "window_days": 30, "recovery_target_pct": 25.0})
    assert frozen["result"]["decision"] == "freeze"
    assert frozen["result"]["estimated_clean_recovery_days"] == 9.0


def test_audit_slo_policy_grades() -> None:
    good = mod.handle_tool("audit_slo_policy", {"policy": {"slo_target": 0.999, "window_days": 30, "rules": mod.DEFAULT_RULES}})
    assert good["ok"] is True
    assert good["result"]["grade"] == "pass"

    bad = mod.handle_tool("audit_slo_policy", {"policy": {"slo_target": 0.999999, "window_days": 3, "rules": []}})
    assert bad["ok"] is True
    assert bad["result"]["grade"] == "fail"


def test_error_handling() -> None:
    assert mod.handle_tool("missing")["ok"] is False
    assert mod.handle_tool("compute_error_budget", {"slo_target": 1.0})["ok"] is False
    assert mod.handle_tool("evaluate_burn_alerts", {"slo_target": 0.999, "window_error_rates": {}})["ok"] is False
    assert mod.handle_tool("estimate_exhaustion_eta", {"slo_target": 0.999, "remaining_budget_pct": 10, "current_error_rate": 1.5})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-sla-budget-burn"
    assert len(listed["tools"]) == 5

    payload = json.dumps({"slo_target": 0.999, "window_days": 30})
    assert mod.main(["--tool", "compute_error_budget", "--args", payload]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert mod.main(["--tool", "compute_error_budget", "--args", "nope"]) == 2
