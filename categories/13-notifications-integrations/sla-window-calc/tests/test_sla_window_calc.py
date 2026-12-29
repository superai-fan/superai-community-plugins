"""Unit tests for superai-sla-window-calc."""

from __future__ import annotations

import pytest

from src.sla_window_calc import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_business_elapsed,
    evaluate_ticket_sla,
    handle_tool_call,
    main,
    project_sla_deadline,
    summarize_sla_batch,
)


def test_elapsed_single_workday_and_pauses():
    res = compute_business_elapsed(
        start="2026-10-05T09:00:00Z",
        end="2026-10-05T17:00:00Z",
        pauses=[{"start": "2026-10-05T12:00:00Z", "end": "2026-10-05T13:00:00Z"}],
    )
    assert res["gross_business_minutes"] == 480.0
    assert res["paused_business_minutes"] == 60.0
    assert res["elapsed_business_minutes"] == 420.0


def test_elapsed_skips_weekend_and_holiday():
    schedule = {
        "utc_offset_hours": 0,
        "work_start": "09:00",
        "work_end": "17:00",
        "workdays": [0, 1, 2, 3, 4],
        "holidays": ["2026-10-05"],
    }
    res = compute_business_elapsed(
        start="2026-10-02T16:00:00Z",
        end="2026-10-06T10:00:00Z",
        schedule=schedule,
    )
    assert res["elapsed_business_minutes"] == 120.0
    assert res["workday_windows_crossed"] == 2


def test_elapsed_respects_timezone_offset():
    schedule = {
        "utc_offset_hours": 8,
        "work_start": "09:00",
        "work_end": "18:00",
        "workdays": [0, 1, 2, 3, 4],
    }
    res = compute_business_elapsed(
        start="2026-10-05T01:00:00Z",
        end="2026-10-05T04:00:00Z",
        schedule=schedule,
    )
    assert res["elapsed_business_minutes"] == 180.0


def test_project_sla_deadline_across_weekend():
    res = project_sla_deadline(
        start="2026-10-02T15:00:00Z",
        target_minutes=240,
    )
    assert res["deadline_utc"] == "2026-10-05T11:00:00Z"
    assert res["days_spanned"] == 3


def test_evaluate_ticket_sla_statuses():
    on_track = evaluate_ticket_sla(
        "T-1", "2026-10-05T09:00:00Z", "2026-10-05T11:00:00Z", target_minutes=240
    )
    assert on_track["status"] == "on_track"
    assert on_track["remaining_business_minutes"] == 120.0

    at_risk = evaluate_ticket_sla(
        "T-2", "2026-10-05T09:00:00Z", "2026-10-05T12:30:00Z", target_minutes=240
    )
    assert at_risk["status"] == "at_risk"

    breached = evaluate_ticket_sla(
        "T-3", "2026-10-05T09:00:00Z", "2026-10-05T15:00:00Z", target_minutes=240
    )
    assert breached["status"] == "breached"
    assert breached["breached"] is True


def test_summarize_sla_batch():
    tickets = [
        {"ticket_id": "A", "created_at": "2026-10-05T09:00:00Z", "evaluated_at": "2026-10-05T10:00:00Z", "target_minutes": 120, "priority": "p1"},
        {"ticket_id": "B", "created_at": "2026-10-05T09:00:00Z", "evaluated_at": "2026-10-05T14:00:00Z", "target_minutes": 120, "priority": "p1"},
    ]
    summary = summarize_sla_batch(tickets)
    assert summary["total_tickets"] == 2
    assert summary["breached_count"] == 1
    assert summary["compliance_pct"] == 50.0
    assert summary["by_priority"]["p1"]["breached"] == 1


def test_validation_errors():
    with pytest.raises(ValueError):
        compute_business_elapsed("2026-10-05T12:00:00Z", "2026-10-05T09:00:00Z")
    with pytest.raises(ValueError):
        project_sla_deadline("2026-10-05T09:00:00Z", -10)
    with pytest.raises(ValueError):
        evaluate_ticket_sla("T", "2026-10-05T09:00:00Z", "2026-10-05T10:00:00Z", 0)


def test_dispatch_and_cli(capsys):
    assert PLUGIN_ID == "superai-sla-window-calc"
    assert len(TOOL_SPEC) == 4
    ok = handle_tool_call("project_sla_deadline", {"start": "2026-10-05T09:00:00Z", "target_minutes": 60})
    assert ok["ok"] is True
    assert ok["result"]["deadline_utc"] == "2026-10-05T10:00:00Z"
    assert handle_tool_call("unknown", {})["ok"] is False
    assert main(["--list-tools"]) == 0
    assert PLUGIN_ID in capsys.readouterr().out
