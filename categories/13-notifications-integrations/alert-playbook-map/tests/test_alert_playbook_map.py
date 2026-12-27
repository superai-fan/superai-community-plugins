"""Unit tests for alert-playbook-map."""

from __future__ import annotations

import json

import pytest

from src.alert_playbook_map import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_alert_runbooks,
    build_coverage_report,
    check_owner_hygiene,
    find_orphan_runbooks,
    handle_tool_call,
    main,
)


def _sample_data() -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    alerts = [
        {"rule": "api_5xx", "severity": "SEV1", "owner": "sre", "runbook_url": "https://docs.example.com/rb/api-5xx"},
        {"rule": "db_lag", "severity": "SEV2", "owner": "dba", "runbook_url": "https://docs.example.com/rb/db-lag"},
        {"rule": "cache_miss", "severity": "SEV3", "owner": "platform", "runbook_url": "https://docs.example.com/rb/missing"},
        {"rule": "disk_full", "severity": "SEV1", "owner": "", "runbook_url": ""},
    ]
    runbooks = [
        {"url": "https://docs.example.com/rb/api-5xx", "title": "API 5xx", "owner": "sre", "last_reviewed": "2026-06-01"},
        {"url": "https://docs.example.com/rb/db-lag", "title": "DB Lag", "owner": "sre", "last_reviewed": "2025-01-01"},
        {"url": "https://docs.example.com/rb/old-job", "title": "Old Job", "owner": "ops", "last_reviewed": "2026-05-01"},
    ]
    return alerts, runbooks


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-alert-playbook-map"
    assert [t["name"] for t in TOOL_SPEC] == [
        "audit_alert_runbooks",
        "find_orphan_runbooks",
        "check_owner_hygiene",
        "build_coverage_report",
    ]


def test_audit_alert_runbooks_detects_missing_broken_and_stale() -> None:
    alerts, runbooks = _sample_data()
    res = audit_alert_runbooks(alerts, runbooks, as_of_date="2026-06-30", max_stale_days=180)
    assert res["total_alerts"] == 4
    assert res["covered_alerts"] == 2
    assert res["coverage_pct"] == 50.0
    assert res["high_severity_gaps"] == 1
    codes = {i["code"] for i in res["issues"]}
    assert codes == {"stale_runbook", "broken_link", "missing_link"}


def test_find_orphan_runbooks() -> None:
    alerts, runbooks = _sample_data()
    res = find_orphan_runbooks(alerts, runbooks)
    assert res["orphan_count"] == 1
    assert res["orphans"][0]["url"] == "https://docs.example.com/rb/old-job"


def test_check_owner_hygiene_flags_mismatch_and_missing() -> None:
    alerts, runbooks = _sample_data()
    res = check_owner_hygiene(alerts, runbooks)
    assert res["mismatch_count"] == 1
    assert res["mismatches"][0]["rule"] == "db_lag"
    assert "alert:disk_full" in res["missing_owners"]


def test_build_coverage_report_markdown() -> None:
    alerts, runbooks = _sample_data()
    rep = build_coverage_report(alerts, runbooks, as_of_date="2026-06-30")
    assert rep["coverage_pct"] == 50.0
    assert rep["orphan_count"] == 1
    assert "# Alert-to-Runbook Coverage Report" in rep["markdown_report"]
    assert "| SEV1 | 1 | 2 | 50.0% |" in rep["markdown_report"]


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="max_stale_days"):
        audit_alert_runbooks([], [], max_stale_days=0)
    with pytest.raises(ValueError, match="Invalid ISO date"):
        audit_alert_runbooks([], [], as_of_date="not-a-date")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    alerts, runbooks = _sample_data()
    out = handle_tool_call("find_orphan_runbooks", {"alerts": alerts, "runbooks": runbooks})
    assert out["ok"] is True
    assert out["result"]["orphan_count"] == 1

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4


def test_unsafe_scheme_flagged() -> None:
    res = audit_alert_runbooks(
        [{"rule": "bad", "severity": "SEV3", "runbook_url": "ftp://docs.example.com/rb"}],
        [],
    )
    assert res["issues"][0]["code"] == "unsafe_scheme"
