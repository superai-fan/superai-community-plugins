"""Unit tests for approval-sla-router."""

from __future__ import annotations

import json

import pytest

from src.approval_sla_router import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_reminder_payloads,
    evaluate_approval_dag,
    handle_tool_call,
    main,
    plan_timeout_escalations,
    resolve_delegations,
)


def _sample_stages() -> list[dict[str, object]]:
    return [
        {"id": "peer", "name": "Peer Review", "approvers": ["alice", "bob"], "quorum": 1, "sla_hours": 2, "escalation_to": "team-lead"},
        {"id": "security", "name": "Security Gate", "approvers": ["sec-lead"], "depends_on": ["peer"], "quorum": 1, "sla_hours": 4, "escalation_to": "ciso-delegate"},
    ]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-approval-sla-router"
    assert [t["name"] for t in TOOL_SPEC] == [
        "resolve_delegations",
        "evaluate_approval_dag",
        "plan_timeout_escalations",
        "build_reminder_payloads",
    ]


def test_resolve_delegations_chain_and_cycle_detection() -> None:
    res = resolve_delegations(["alice", "bob"], delegations={"alice": "carol", "carol": "dave"})
    assert res["effective_approvers"] == ["dave", "bob"]
    assert res["delegated_count"] == 1
    assert res["chains"][0]["chain"] == ["alice", "carol", "dave"]

    with pytest.raises(ValueError, match="cycle"):
        resolve_delegations(["alice"], delegations={"alice": "bob", "bob": "alice"})


def test_evaluate_approval_dag_approved_with_delegation() -> None:
    res = evaluate_approval_dag(
        request_id="CHG-101",
        title="Rotate signing key",
        requested_at="2026-06-22T08:00:00Z",
        now="2026-06-22T11:00:00Z",
        stages=_sample_stages(),
        delegations={"alice": "carol"},
        decisions=[
            {"stage_id": "peer", "approver": "carol", "decision": "approve", "timestamp": "2026-06-22T09:00:00Z"},
            {"stage_id": "security", "approver": "sec-lead", "decision": "approved", "timestamp": "2026-06-22T10:00:00Z"},
        ],
    )
    assert res["overall_status"] == "approved"
    assert res["pending_stage_count"] == 0
    assert len(res["audit_trail"]) == 2
    assert res["stages"][0]["approved_by"] == ["carol"]


def test_evaluate_approval_dag_rejection_cancels_downstream() -> None:
    res = evaluate_approval_dag(
        request_id="CHG-102",
        requested_at="2026-06-22T08:00:00Z",
        now="2026-06-22T09:00:00Z",
        stages=_sample_stages(),
        decisions=[{"stage_id": "peer", "approver": "bob", "decision": "reject", "timestamp": "2026-06-22T08:30:00Z"}],
    )
    assert res["overall_status"] == "rejected"
    assert res["stages"][1]["status"] == "cancelled"


def test_evaluate_approval_dag_detects_stage_cycle() -> None:
    cyclic = [
        {"id": "a", "approvers": ["u1"], "depends_on": ["b"]},
        {"id": "b", "approvers": ["u2"], "depends_on": ["a"]},
    ]
    with pytest.raises(ValueError, match="Cycle"):
        evaluate_approval_dag("CHG-CYC", "2026-06-22T08:00:00Z", "2026-06-22T09:00:00Z", cyclic)


def test_plan_timeout_escalations_overdue_and_due_soon() -> None:
    plan = plan_timeout_escalations(
        request_id="CHG-103",
        requested_at="2026-06-22T08:00:00Z",
        now="2026-06-22T11:30:00Z",
        stages=_sample_stages(),
        warn_lead_minutes=60,
    )
    assert plan["overdue_count"] == 1
    esc = plan["escalations"][0]
    assert esc["stage_id"] == "peer"
    assert esc["urgency"] == "overdue"
    assert esc["route_to"][0] == "team-lead"

    soon = plan_timeout_escalations(
        request_id="CHG-104",
        requested_at="2026-06-22T08:00:00Z",
        now="2026-06-22T09:30:00Z",
        stages=_sample_stages(),
        warn_lead_minutes=45,
    )
    assert soon["due_soon_count"] == 1


def test_build_reminder_payloads_rfc2606_url() -> None:
    out = build_reminder_payloads(
        request_id="CHG-105",
        title="Prod schema migration",
        requested_at="2026-06-22T08:00:00Z",
        now="2026-06-22T11:00:00Z",
        stages=_sample_stages(),
    )
    assert out["reminder_count"] == 1
    rem = out["reminders"][0]
    assert rem["channel_priority"] == "high"
    assert rem["subject"].startswith("[ESCALATE]")
    assert rem["action_url"] == "https://api.example.com/approvals/chg-105"

    with pytest.raises(ValueError, match="scheme"):
        build_reminder_payloads("CHG-105", "2026-06-22T08:00:00Z", "2026-06-22T09:00:00Z", _sample_stages(), base_url="ftp://bad")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("resolve_delegations", {"approvers": ["a"], "delegations": {"a": "b"}})
    assert out["ok"] is True
    assert out["result"]["effective_approvers"] == ["b"]

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
