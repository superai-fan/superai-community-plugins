"""Tests for budget-circuit-guard plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import budget_circuit_guard as mod  # noqa: E402


def test_evaluate_budget_states_transitions() -> None:
    ok_res = mod.handle_tool("evaluate_budget_state", {"daily_spend": 10, "daily_limit": 100})
    assert ok_res["ok"] is True and ok_res["result"]["state"] == "CLOSED"

    warn_res = mod.handle_tool("evaluate_budget_state", {"daily_spend": 75, "daily_limit": 100})
    assert warn_res["result"]["state"] == "WARN"
    assert warn_res["result"]["recommended_tier"] == "balanced"

    thr_res = mod.handle_tool("evaluate_budget_state", {"daily_spend": 92, "daily_limit": 100})
    assert thr_res["result"]["state"] == "THROTTLE"
    assert thr_res["result"]["throttle_factor"] == 0.25

    open_res = mod.handle_tool("evaluate_budget_state", {"daily_spend": 10, "daily_limit": 100, "monthly_spend": 500, "monthly_limit": 500})
    assert open_res["result"]["state"] == "OPEN"
    assert open_res["result"]["trigger_scope"] == "monthly"
    assert open_res["result"]["allow_request"] is False


def test_forecast_burn_rate_detects_overage() -> None:
    res = mod.handle_tool(
        "forecast_burn_rate",
        {
            "budget_limit": 100.0,
            "spent_so_far": 40.0,
            "elapsed_hours": 10.0,
            "period_hours": 40.0,
            "recent_hourly_spend": [5.0, 6.0, 7.0],
        },
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["risk_level"] == "high"
    assert data["projected_overage"] > 0
    assert data["hours_to_exhaustion"] is not None


def test_forecast_burn_rate_healthy() -> None:
    res = mod.handle_tool(
        "forecast_burn_rate",
        {"budget_limit": 500.0, "spent_so_far": 20.0, "elapsed_hours": 10.0, "period_hours": 100.0},
    )
    assert res["ok"] is True
    assert res["result"]["risk_level"] == "low"
    assert res["result"]["projected_overage"] == 0.0


def test_simulate_tenant_guard_stream() -> None:
    res = mod.handle_tool(
        "simulate_tenant_guard",
        {
            "tenant_limits": {"team-a": 10.0, "team-b": 50.0},
            "events": [
                {"tenant": "team-a", "cost": 6.0},
                {"tenant": "team-a", "cost": 2.0},
                {"tenant": "team-a", "cost": 1.5},
                {"tenant": "team-a", "cost": 2.0},
                {"tenant": "team-b", "cost": 10.0},
            ],
        },
    )
    assert res["ok"] is True
    decisions = [d["decision"] for d in res["result"]["decisions"]]
    assert decisions == ["ALLOW", "WARN", "THROTTLE", "BLOCK", "ALLOW"]
    assert res["result"]["final_spend"]["team-a"] == 9.5


def test_validation_errors() -> None:
    assert mod.handle_tool("evaluate_budget_state", {})["ok"] is False
    assert mod.handle_tool("evaluate_budget_state", {"daily_limit": 10, "warn_ratio": 0.95, "throttle_ratio": 0.8})["ok"] is False
    assert mod.handle_tool("simulate_tenant_guard", {"tenant_limits": {"a": 10}, "events": [{"tenant": "b", "cost": 1}]})["ok"] is False
    assert mod.handle_tool("bad_tool", {})["ok"] is False


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 3
    rc = mod.main(["--tool", "evaluate_budget_state", "--args", json.dumps({"daily_spend": 5, "daily_limit": 20})])
    assert rc == 0
    assert json.loads(capsys.readouterr().out)["result"]["state"] == "CLOSED"


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID == "superai-budget-circuit-guard"
    assert manifest["category"] == "用量与计费"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["homepage"] == "https://superai.fan/plugins/budget-circuit-guard"
    assert len(manifest) == 14
