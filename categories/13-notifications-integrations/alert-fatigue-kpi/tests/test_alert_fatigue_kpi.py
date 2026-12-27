"""Unit tests for alert-fatigue-kpi."""

from __future__ import annotations

import json

import pytest

from src.alert_fatigue_kpi import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_fatigue_kpis,
    handle_tool_call,
    main,
    plan_weekly_targets,
    rank_noisy_services,
    render_kpi_markdown,
)


def _sample_alerts() -> list[dict[str, object]]:
    return [
        {"service": "api", "timestamp": "2026-06-29T02:00:00Z", "actionable": False, "auto_resolved": True, "acked": False},
        {"service": "api", "timestamp": "2026-06-29T03:00:00Z", "actionable": False, "auto_resolved": True, "acked": False},
        {"service": "api", "timestamp": "2026-06-29T11:00:00Z", "actionable": True, "auto_resolved": False, "acked": True},
        {"service": "api", "timestamp": "2026-06-29T14:00:00Z", "actionable": False, "auto_resolved": False, "acked": True},
        {"service": "db", "timestamp": "2026-06-29T10:00:00Z", "actionable": True, "auto_resolved": False, "acked": True},
    ]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-alert-fatigue-kpi"
    assert [t["name"] for t in TOOL_SPEC] == [
        "compute_fatigue_kpis",
        "rank_noisy_services",
        "plan_weekly_targets",
        "render_kpi_markdown",
    ]


def test_compute_fatigue_kpis_ratios_and_grade() -> None:
    res = compute_fatigue_kpis(_sample_alerts(), business_hours=[9, 18])
    assert res["total_alerts"] == 5
    assert res["actionable_pct"] == 40.0
    assert res["noise_pct"] == 60.0
    assert res["auto_resolve_pct"] == 40.0
    assert res["ack_pct"] == 60.0
    assert res["off_hours_pct"] == 40.0
    assert res["fatigue_grade"] == "D"


def test_rank_noisy_services_and_gini() -> None:
    res = rank_noisy_services(_sample_alerts())
    assert res["service_count"] == 2
    assert res["services"][0]["service"] == "api"
    assert res["services"][0]["noise_pct"] == 75.0
    assert res["alert_gini"] > 0.2


def test_plan_weekly_targets_progressive() -> None:
    plan = plan_weekly_targets(_sample_alerts(), weeks=4, target_actionable_pct=80.0)
    assert plan["baseline_actionable_pct"] == 40.0
    assert plan["gap_pct"] == 40.0
    assert plan["milestones"][0]["target_actionable_pct"] == 50.0
    assert plan["milestones"][-1]["target_actionable_pct"] == 80.0


def test_render_kpi_markdown() -> None:
    board = render_kpi_markdown(_sample_alerts(), team="Payments SRE")
    assert "# Alert Fatigue KPI Board — Payments SRE" in board["markdown"]
    assert "| api | 4 | 3 | 2 | 75.0% |" in board["markdown"]


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="business_hours"):
        compute_fatigue_kpis([], business_hours=[24, 8])
    with pytest.raises(ValueError, match="weeks"):
        plan_weekly_targets([], weeks=20)


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("compute_fatigue_kpis", {"alerts": _sample_alerts()})
    assert out["ok"] is True
    assert out["result"]["fatigue_grade"] == "D"

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4


def test_empty_alerts_grade_a() -> None:
    res = compute_fatigue_kpis([])
    assert res["fatigue_grade"] == "A"
    assert res["actionable_pct"] == 100.0
