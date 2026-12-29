"""Unit tests for sla-error-budget."""

from __future__ import annotations

import json

import pytest

from src.sla_error_budget import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_burn_rate_matrix,
    compute_error_budget,
    evaluate_burn_alerts,
    handle_tool_call,
    main,
    project_budget_exhaustion,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-sla-error-budget"
    assert [t["name"] for t in TOOL_SPEC] == [
        "compute_error_budget",
        "build_burn_rate_matrix",
        "evaluate_burn_alerts",
        "project_budget_exhaustion",
    ]


def test_compute_error_budget_time_and_events() -> None:
    res = compute_error_budget(
        slo_target_pct=99.9,
        window_days=30,
        downtime_minutes=21.6,
        total_events=100000,
        bad_events=120,
    )
    assert res["allowed_downtime_minutes"] == 43.2
    assert res["time_budget_consumed_pct"] == 50.0
    assert res["event_based"]["allowed_bad_events"] == 100.0
    assert res["event_based"]["event_budget_consumed_pct"] == 120.0
    assert res["budget_exhausted"] is True
    assert res["release_policy"] == "freeze_feature_releases"


def test_build_burn_rate_matrix_999() -> None:
    mat = build_burn_rate_matrix(slo_target_pct=99.9, window_days=30)
    assert mat["rule_count"] == 3
    fast = mat["rules"][0]
    assert fast["id"] == "fast_burn_page"
    assert fast["error_rate_threshold_pct"] == 1.44
    assert fast["budget_consumed_over_long_window_pct"] == 2.0


def test_evaluate_burn_alerts_triggers_page_only_when_both_windows_breach() -> None:
    res = evaluate_burn_alerts(
        slo_target_pct=99.9,
        window_days=30,
        observations=[
            {"rule_id": "fast_burn_page", "long_window_error_rate_pct": 1.8, "short_window_error_rate_pct": 2.1},
            {"rule_id": "medium_burn_page", "long_window_error_rate_pct": 0.9, "short_window_error_rate_pct": 0.2},
            {"rule_id": "slow_burn_ticket", "long_window_error_rate_pct": 0.15, "short_window_error_rate_pct": 0.12},
        ],
    )
    assert res["firing_count"] == 2
    assert res["page_alert_count"] == 1
    assert res["ticket_alert_count"] == 1
    assert res["non_firing_rules"] == ["medium_burn_page"]


def test_project_budget_exhaustion_states() -> None:
    crit = project_budget_exhaustion(
        slo_target_pct=99.9,
        window_days=30,
        consumed_budget_pct=50.0,
        observed_error_rate_pct=2.0,
        now="2026-06-28T12:00:00Z",
    )
    assert crit["observed_burn_rate"] == 20.0
    assert crit["hours_to_exhaustion"] == 18.0
    assert crit["status"] == "critical"

    sust = project_budget_exhaustion(slo_target_pct=99.9, observed_error_rate_pct=0.0)
    assert sust["status"] == "sustainable"
    assert sust["hours_to_exhaustion"] is None


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="slo_target_pct"):
        compute_error_budget(slo_target_pct=0)
    with pytest.raises(ValueError, match="bad_events"):
        compute_error_budget(total_events=10, bad_events=20)
    with pytest.raises(ValueError, match="Unknown rule_id"):
        evaluate_burn_alerts([{"rule_id": "ghost"}])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("build_burn_rate_matrix", {"slo_target_pct": 99.95, "window_days": 30})
    assert out["ok"] is True
    assert out["result"]["rule_count"] == 3

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4


def test_already_exhausted_projection() -> None:
    res = project_budget_exhaustion(consumed_budget_pct=110.0, observed_error_rate_pct=0.5)
    assert res["status"] == "already_exhausted"
    assert res["hours_to_exhaustion"] == 0.0
