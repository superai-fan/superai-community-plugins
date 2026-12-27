"""Unit tests for cron-notify-guard."""

from __future__ import annotations

import json

import pytest

from src.cron_notify_guard import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_job_heartbeats,
    build_escalation_alerts,
    compute_expected_runs,
    handle_tool_call,
    main,
    summarize_job_reliability,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-cron-notify-guard"
    assert [t["name"] for t in TOOL_SPEC] == [
        "compute_expected_runs",
        "audit_job_heartbeats",
        "build_escalation_alerts",
        "summarize_job_reliability",
    ]


def test_compute_expected_runs_every_15_min() -> None:
    res = compute_expected_runs("*/15 * * * *", "2026-06-29T10:00:00Z", "2026-06-29T11:00:00Z")
    assert res["expected_count"] == 5
    assert res["expected_runs"][0] == "2026-06-29T10:00:00Z"
    assert res["expected_runs"][-1] == "2026-06-29T11:00:00Z"


def test_audit_job_heartbeats_detects_missed_late_failed_and_overlap() -> None:
    hbs = [
        {"started_at": "2026-06-29T10:01:00Z", "finished_at": "2026-06-29T10:20:00Z", "status": "ok"},
        {"started_at": "2026-06-29T10:18:00Z", "finished_at": "2026-06-29T10:25:00Z", "status": "failed"},
        {"started_at": "2026-06-29T10:40:00Z", "finished_at": "2026-06-29T10:42:00Z", "status": "ok"},
    ]
    res = audit_job_heartbeats(
        job_name="billing-sync",
        cron="*/15 * * * *",
        window_start="2026-06-29T10:00:00Z",
        window_end="2026-06-29T10:45:00Z",
        heartbeats=hbs,
        grace_minutes=5,
    )
    assert res["expected_count"] == 4
    assert res["on_time_count"] == 1
    assert res["failed_count"] == 1
    assert res["late_count"] == 1
    assert res["missed_count"] == 1
    assert res["overlap_count"] == 1


def test_build_escalation_alerts_severities() -> None:
    jobs = [
        {"name": "critical-backup", "cron": "0 * * * *", "critical": True, "owner": "dba", "heartbeats": []},
        {"name": "minor-digest", "cron": "0 * * * *", "critical": False, "owner": "ops", "heartbeats": [{"started_at": "2026-06-29T10:00:00Z", "status": "ok"}, {"started_at": "2026-06-29T11:00:00Z", "status": "ok"}]},
    ]
    res = build_escalation_alerts(jobs, "2026-06-29T10:00:00Z", "2026-06-29T11:00:00Z")
    assert res["alert_count"] == 1
    assert res["alerts"][0]["severity"] == "SEV1"


def test_summarize_job_reliability() -> None:
    jobs = [
        {"name": "ok-job", "cron": "0 * * * *", "heartbeats": [{"started_at": "2026-06-29T10:00:00Z", "finished_at": "2026-06-29T10:01:00Z", "status": "ok"}]},
    ]
    res = summarize_job_reliability(jobs, "2026-06-29T10:00:00Z", "2026-06-29T10:00:00Z")
    assert res["average_adherence_pct"] == 100.0
    assert res["jobs"][0]["avg_runtime_seconds"] == 60.0


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="5 fields"):
        compute_expected_runs("*/5 * *", "2026-06-29T10:00:00Z", "2026-06-29T11:00:00Z")
    with pytest.raises(ValueError, match="out of range"):
        compute_expected_runs("75 * * * *", "2026-06-29T10:00:00Z", "2026-06-29T11:00:00Z")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("compute_expected_runs", {"cron": "0 * * * *", "window_start": "2026-06-29T10:00:00Z", "window_end": "2026-06-29T12:00:00Z"})
    assert out["ok"] is True
    assert out["result"]["expected_count"] == 3

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4


def test_negative_grace_rejected() -> None:
    with pytest.raises(ValueError, match="negative"):
        audit_job_heartbeats("j", "0 * * * *", "2026-06-29T10:00:00Z", "2026-06-29T10:00:00Z", [], grace_minutes=-1)
