"""Unit tests for finops-budget-var."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    evaluate_budget_variance,
    generate_variance_actions,
    handle_tool_call,
    project_month_end_run_rate,
    track_forecast_accuracy,
)
from src.finops_budget_var import main

SAMPLE_ITEMS = [
    {"team": "ai-lab", "budget_usd": 10000.0, "forecast_usd": 11000.0, "actual_usd": 13500.0, "driver": "gpu_burst"},
    {"team": "platform", "budget_usd": 8000.0, "forecast_usd": 8000.0, "actual_usd": 8500.0, "driver": "storage"},
    {"team": "web", "budget_usd": 5000.0, "forecast_usd": 5000.0, "actual_usd": 5050.0, "driver": "steady"},
    {"team": "data", "budget_usd": 6000.0, "forecast_usd": 5800.0, "actual_usd": 4500.0, "driver": "rightsizing"},
]


def test_evaluate_budget_variance_statuses() -> None:
    res = evaluate_budget_variance(SAMPLE_ITEMS)
    assert res["plugin_id"] == PLUGIN_ID
    assert res["summary"]["status_counts"] == {
        "favorable": 1,
        "on_track": 1,
        "watch": 1,
        "unfavorable": 1,
    }
    assert res["teams"][0]["team"] == "ai-lab"
    assert res["summary"]["net_variance_usd"] == pytest.approx(2550.0)


def test_project_month_end_run_rate() -> None:
    res = project_month_end_run_rate(
        [{"team": "api", "budget_usd": 3000.0, "actual_usd": 1800.0}],
        elapsed_days=15,
        days_in_month=30,
    )
    t = res["teams"][0]
    assert t["daily_pace_usd"] == pytest.approx(120.0)
    assert t["projected_month_end_usd"] == pytest.approx(3600.0)
    assert t["safe_remaining_daily_cap_usd"] == pytest.approx(80.0)
    assert t["on_pace_to_exceed"] is True


def test_track_forecast_accuracy_under_forecast() -> None:
    res = track_forecast_accuracy(
        [
            {"forecast_usd": 1000.0, "actual_usd": 1200.0},
            {"forecast_usd": 2000.0, "actual_usd": 2200.0},
        ]
    )
    assert res["period_count"] == 2
    assert res["under_forecast_count"] == 2
    assert res["bias_classification"] == "systematic_under_forecast"
    assert res["wape_pct"] == pytest.approx(11.76, abs=0.05)


def test_generate_variance_actions_priorities() -> None:
    res = generate_variance_actions(SAMPLE_ITEMS)
    by_team = {a["team"]: a for a in res["actions"]}
    assert by_team["ai-lab"]["priority"] == "p0"
    assert by_team["platform"]["priority"] == "p2"
    assert by_team["data"]["priority"] == "info"
    assert "web" not in by_team


def test_elapsed_equals_days_in_month() -> None:
    res = project_month_end_run_rate([{"team": "x", "budget_usd": 1000.0, "actual_usd": 900.0}], elapsed_days=30, days_in_month=30)
    assert res["remaining_days"] == 0
    assert res["teams"][0]["safe_remaining_daily_cap_usd"] == 0.0


def test_track_forecast_balanced() -> None:
    res = track_forecast_accuracy(
        [
            {"forecast_usd": 1000.0, "actual_usd": 990.0},
            {"forecast_usd": 1000.0, "actual_usd": 1010.0},
        ]
    )
    assert res["bias_classification"] == "balanced"


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        evaluate_budget_variance([])
    with pytest.raises(ValueError, match="Duplicate"):
        evaluate_budget_variance([SAMPLE_ITEMS[0], SAMPLE_ITEMS[0]])
    with pytest.raises(ValueError, match="watch_threshold_pct"):
        evaluate_budget_variance(SAMPLE_ITEMS, watch_threshold_pct=20.0, unfavorable_threshold_pct=10.0)
    with pytest.raises(ValueError, match="elapsed_days"):
        project_month_end_run_rate(SAMPLE_ITEMS, elapsed_days=35, days_in_month=30)
    with pytest.raises(ValueError, match="non-empty"):
        track_forecast_accuracy([])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("evaluate_budget_variance", {"items": SAMPLE_ITEMS})
    assert out["plugin_id"] == PLUGIN_ID
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
