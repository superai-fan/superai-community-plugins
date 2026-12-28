"""Unit tests for maintenance-win-pub."""

from __future__ import annotations

import json

import pytest

from src.maintenance_win_pub import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_countdown_schedule,
    detect_window_overlaps,
    handle_tool_call,
    main,
    publish_maintenance_notice,
    summarize_maintenance_calendar,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-maintenance-win-pub"
    assert [t["name"] for t in TOOL_SPEC] == [
        "publish_maintenance_notice",
        "detect_window_overlaps",
        "build_countdown_schedule",
        "summarize_maintenance_calendar",
    ]


def test_publish_maintenance_notice_outputs_banner_email_ics() -> None:
    out = publish_maintenance_notice(
        window_id="MW-2026-09",
        title="Primary DB upgrade",
        start_at="2026-07-12T02:00:00Z",
        end_at="2026-07-12T03:30:00Z",
        services=["orders-api", "billing"],
        impact="downtime",
    )
    assert out["duration_minutes"] == 90.0
    assert "[MAINTENANCE]" in out["banner"]
    assert "CST" in out["timezone_schedule"]
    assert "BEGIN:VCALENDAR" in out["ics"]
    assert out["status_url"] == "https://status.example.test/maintenance/mw-2026-09"


def test_detect_window_overlaps_shared_services() -> None:
    windows = [
        {"window_id": "MW-1", "start_at": "2026-07-12T02:00:00Z", "end_at": "2026-07-12T04:00:00Z", "services": ["api", "db"]},
        {"window_id": "MW-2", "start_at": "2026-07-12T03:00:00Z", "end_at": "2026-07-12T05:00:00Z", "services": ["db"]},
        {"window_id": "MW-3", "start_at": "2026-07-12T03:00:00Z", "end_at": "2026-07-12T05:00:00Z", "services": ["cdn-edge"]},
    ]
    res = detect_window_overlaps(windows)
    assert res["overlap_count"] == 1
    assert res["overlaps"][0]["shared_services"] == ["db"]
    assert res["overlaps"][0]["overlap_minutes"] == 60.0


def test_build_countdown_schedule() -> None:
    res = build_countdown_schedule("MW-1", "2026-07-12T02:00:00Z", "2026-07-12T03:00:00Z", lead_hours=[24, 1])
    assert res["milestone_count"] == 4
    assert res["milestones"][0]["timestamp"] == "2026-07-11T02:00:00Z"
    assert res["milestones"][-1]["kind"] == "maintenance_end"


def test_summarize_maintenance_calendar() -> None:
    windows = [
        {"start_at": "2026-07-12T02:00:00Z", "end_at": "2026-07-12T03:00:00Z", "services": ["api"], "impact": "downtime"},
        {"start_at": "2026-07-19T02:00:00Z", "end_at": "2026-07-19T02:30:00Z", "services": ["api", "web"], "impact": "degraded"},
    ]
    res = summarize_maintenance_calendar(windows)
    assert res["window_count"] == 2
    assert res["high_impact_count"] == 1
    assert res["services"]["api"]["total_minutes"] == 90.0


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="after start_at"):
        publish_maintenance_notice("MW-X", "Bad", "2026-07-12T03:00:00Z", "2026-07-12T02:00:00Z")
    with pytest.raises(ValueError, match="impact"):
        publish_maintenance_notice("MW-X", "Bad", "2026-07-12T02:00:00Z", "2026-07-12T03:00:00Z", impact="catastrophic")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("build_countdown_schedule", {"window_id": "MW-1", "start_at": "2026-07-12T02:00:00Z", "end_at": "2026-07-12T03:00:00Z"})
    assert out["ok"] is True
    assert out["result"]["milestone_count"] == 5

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4


def test_bad_url_scheme_rejected() -> None:
    with pytest.raises(ValueError, match="scheme"):
        publish_maintenance_notice("MW-1", "Test", "2026-07-12T02:00:00Z", "2026-07-12T03:00:00Z", status_page_url="ftp://status.example.test")
