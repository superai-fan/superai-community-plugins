"""Unit tests for status-sla-report."""

from __future__ import annotations

import json

import pytest

from src.status_sla_report import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_monthly_sla_report,
    calculate_sla_credits,
    compare_sla_periods,
    compute_net_downtime,
    handle_tool_call,
    main,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-status-sla-report"
    assert [t["name"] for t in TOOL_SPEC] == [
        "compute_net_downtime",
        "calculate_sla_credits",
        "build_monthly_sla_report",
        "compare_sla_periods",
    ]


def test_compute_net_downtime_merges_and_excludes_maintenance() -> None:
    incidents = [
        {"service": "api", "start_at": "2026-06-10T10:00:00Z", "end_at": "2026-06-10T11:00:00Z"},
        {"service": "api", "start_at": "2026-06-10T10:30:00Z", "end_at": "2026-06-10T12:00:00Z"},
    ]
    maintenance = [
        {"service": "api", "start_at": "2026-06-10T10:00:00Z", "end_at": "2026-06-10T10:30:00Z"},
    ]
    res = compute_net_downtime(incidents, maintenance_windows=maintenance)
    api = res["services"]["api"]
    assert api["gross_downtime_minutes"] == 120.0
    assert api["excluded_maintenance_minutes"] == 30.0
    assert api["net_downtime_minutes"] == 90.0


def test_calculate_sla_credits_tiers() -> None:
    assert calculate_sla_credits(99.95, 10000)["credit_pct"] == 0.0
    t10 = calculate_sla_credits(99.5, 10000)
    assert t10["credit_pct"] == 10.0
    assert t10["credit_usd"] == 1000.0
    t25 = calculate_sla_credits(98.0, 10000)
    assert t25["credit_pct"] == 25.0


def test_build_monthly_sla_report_and_markdown() -> None:
    report = build_monthly_sla_report(
        month="2026-06",
        services=[
            {"name": "api", "monthly_fee_usd": 10000, "target_sla_pct": 99.9},
            {"name": "web", "monthly_fee_usd": 5000, "target_sla_pct": 99.9},
        ],
        incidents=[
            {"service": "api", "start_at": "2026-06-10T10:00:00Z", "end_at": "2026-06-10T11:30:00Z"},
        ],
    )
    assert report["month_minutes"] == 43200.0
    assert report["breach_count"] == 1
    assert report["total_credit_usd"] == 1000.0
    assert "Monthly SLA & Credit Report" in report["markdown_report"]


def test_compare_sla_periods_trend() -> None:
    prev = {"month": "2026-05", "average_uptime_pct": 99.7, "total_net_downtime_minutes": 120.0, "total_credit_usd": 1000.0}
    cur = {"month": "2026-06", "average_uptime_pct": 99.95, "total_net_downtime_minutes": 20.0, "total_credit_usd": 0.0}
    diff = compare_sla_periods(cur, prev)
    assert diff["trend"] == "improved"
    assert diff["downtime_delta_minutes"] == -100.0
    assert diff["credit_delta_usd"] == -1000.0


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="Invalid month"):
        build_monthly_sla_report("2026-13", [{"name": "api"}])
    with pytest.raises(ValueError, match="uptime_pct"):
        calculate_sla_credits(105.0)


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("calculate_sla_credits", {"uptime_pct": 99.2, "monthly_fee_usd": 2000})
    assert out["ok"] is True
    assert out["result"]["credit_usd"] == 200.0

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4


def test_zero_downtime_report() -> None:
    report = build_monthly_sla_report("2026-06", [{"name": "api", "monthly_fee_usd": 1000}])
    assert report["average_uptime_pct"] == 100.0
    assert report["breach_count"] == 0
    assert report["total_credit_usd"] == 0.0
