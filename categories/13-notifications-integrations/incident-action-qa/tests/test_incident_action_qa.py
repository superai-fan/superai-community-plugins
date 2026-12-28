"""Unit tests for superai-incident-action-qa."""

from __future__ import annotations

import pytest

from src.incident_action_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_action_ledger,
    compute_closure_kpis,
    detect_repeat_root_causes,
    handle_tool_call,
    main,
    render_action_review_md,
)


def _sample_items():
    return [
        {
            "id": "AI-1",
            "incident_id": "INC-1",
            "priority": "p0",
            "status": "open",
            "owner": "alice",
            "created_date": "2026-10-01",
            "due_date": "2026-10-08",
            "root_cause_tags": ["timeout", "retry-storm"],
        },
        {
            "id": "AI-2",
            "incident_id": "INC-2",
            "priority": "p1",
            "status": "closed",
            "owner": "bob",
            "created_date": "2026-10-01",
            "due_date": "2026-10-12",
            "closed_date": "2026-10-10",
            "root_cause_tags": ["timeout"],
        },
        {
            "id": "AI-3",
            "incident_id": "INC-3",
            "priority": "p2",
            "status": "closed",
            "owner": "",
            "created_date": "2026-09-20",
            "due_date": "2026-10-01",
            "closed_date": "2026-10-05",
            "root_cause_tags": ["config-drift"],
        },
        {
            "id": "AI-4",
            "incident_id": "INC-4",
            "priority": "p3",
            "status": "wont_fix",
            "owner": "carol",
            "created_date": "2026-10-01",
            "due_date": "2026-11-01",
        },
    ]


def test_audit_action_ledger_detects_overdue_and_missing_owner():
    res = audit_action_ledger(_sample_items(), as_of_date="2026-10-15")
    assert res["missing_owners"] == ["AI-3"]
    assert res["overdue_critical"] == ["AI-1"]
    assert res["overdue_open"][0]["days_overdue"] == 7
    assert res["closed_late"][0]["id"] == "AI-3"
    assert res["sla_exceeded_open"] == ["AI-1"]


def test_compute_closure_kpis_metrics():
    kpis = compute_closure_kpis(_sample_items(), as_of_date="2026-10-15")
    assert kpis["total_items"] == 4
    assert kpis["wont_fix_count"] == 1
    assert kpis["closed_count"] == 2
    assert kpis["closure_rate_pct"] == 66.67
    assert kpis["on_time_rate_pct"] == 50.0
    assert kpis["median_cycle_days"] == 12.0


def test_detect_repeat_root_causes():
    repeats = detect_repeat_root_causes(_sample_items(), min_occurrences=2)
    assert repeats["recurring_tag_count"] == 1
    theme = repeats["recurring_themes"][0]
    assert theme["tag"] == "timeout"
    assert theme["incident_count"] == 2
    assert theme["open_action_count"] == 1


def test_priority_aliases_normalized():
    items = [
        {"id": "A1", "priority": "sev1", "status": "open", "owner": "x", "created_date": "2026-10-01", "due_date": "2026-10-05"}
    ]
    res = audit_action_ledger(items, as_of_date="2026-10-10")
    assert res["overdue_critical"] == ["A1"]


def test_render_action_review_md():
    doc = render_action_review_md(_sample_items(), as_of_date="2026-10-15", title="Weekly Action Audit")
    assert "# Weekly Action Audit" in doc["markdown"]
    assert "## Priority Breakdown" in doc["markdown"]
    assert "`timeout`" in doc["markdown"]


def test_healthy_ledger_scores_100():
    items = [
        {"id": "H1", "priority": "p1", "status": "closed", "owner": "alice", "created_date": "2026-10-01", "due_date": "2026-10-10", "closed_date": "2026-10-05"}
    ]
    res = audit_action_ledger(items, as_of_date="2026-10-12")
    assert res["health_score"] == 100
    assert res["overdue_open"] == []


def test_validation_errors():
    with pytest.raises(ValueError):
        audit_action_ledger([], "2026-10-15")
    with pytest.raises(ValueError):
        detect_repeat_root_causes(_sample_items(), min_occurrences=1)
    with pytest.raises(ValueError):
        compute_closure_kpis(_sample_items(), "")


def test_dispatch_and_cli(capsys):
    assert PLUGIN_ID == "superai-incident-action-qa"
    assert len(TOOL_SPEC) == 4
    ok = handle_tool_call("compute_closure_kpis", {"items": _sample_items(), "as_of_date": "2026-10-15"})
    assert ok["ok"] is True
    assert handle_tool_call("unknown", {})["ok"] is False
    assert main(["--list-tools"]) == 0
    assert PLUGIN_ID in capsys.readouterr().out
