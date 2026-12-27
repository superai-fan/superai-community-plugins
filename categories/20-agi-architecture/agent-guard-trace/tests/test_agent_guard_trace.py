"""Unit tests for agent-guard-trace."""

from __future__ import annotations

import pytest

from src.agent_guard_trace import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_hitl_approvals,
    handle_tool_call,
    seal_audit_chain,
    summarize_policy_compliance,
    verify_audit_chain,
)


EVENTS = [
    {"id": "e1", "timestamp": 100, "actor": "agent-a", "action": "read_doc", "risk": "low", "decision": "allow", "policy_id": "pol-read"},
    {
        "id": "e2",
        "timestamp": 110,
        "actor": "agent-a",
        "action": "delete_row",
        "risk": "high",
        "decision": "allow",
        "policy_id": "pol-del",
        "approval": {"approver": "alice", "receipt_id": "rec-001", "status": "approved"},
    },
    {"id": "e3", "timestamp": 120, "actor": "agent-a", "action": "export_all", "risk": "critical", "decision": "block", "policy_id": "pol-exp"},
]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-agent-guard-trace"
    assert len(TOOL_SPEC) == 4


def test_seal_and_verify_valid_chain() -> None:
    sealed = seal_audit_chain(EVENTS)
    assert sealed["event_count"] == 3
    check = verify_audit_chain(sealed["sealed_events"])
    assert check["integrity_ok"] is True
    assert check["chain_valid"] is True
    assert check["timestamps_monotonic"] is True


def test_verify_detects_tampering_and_ts_regression() -> None:
    sealed = seal_audit_chain(EVENTS)["sealed_events"]
    sealed[1]["action"] = "drop_table"
    sealed[2]["timestamp"] = 50
    check = verify_audit_chain(sealed)
    assert check["chain_valid"] is False
    assert check["timestamps_monotonic"] is False
    assert check["broken_links"][0]["reason"] == "entry_hash_tampered"


def test_audit_hitl_approvals_compliant() -> None:
    res = audit_hitl_approvals(EVENTS)
    assert res["compliant"] is True
    assert res["approval_coverage"] == 1.0


def test_audit_hitl_approvals_flags_missing_and_self_approval() -> None:
    bad = [
        {"id": "x1", "actor": "bot-1", "action": "prod_write", "risk": "high", "decision": "allow"},
        {
            "id": "x2",
            "actor": "bot-1",
            "action": "prod_del",
            "risk": "critical",
            "decision": "allow",
            "approval": {"approver": "bot-1", "receipt_id": "r2", "status": "approved"},
        },
    ]
    res = audit_hitl_approvals(bad, forbid_self_approval=True)
    assert res["compliant"] is False
    reasons = {v["reason"] for v in res["violations"]}
    assert "missing_approval_receipt" in reasons
    assert "self_approval_forbidden" in reasons


def test_summarize_policy_compliance() -> None:
    sealed = seal_audit_chain(EVENTS)["sealed_events"]
    res = summarize_policy_compliance(sealed)
    assert res["block_rate"] == pytest.approx(1 / 3, abs=1e-4)
    assert res["hitl_compliant"] is True
    assert res["chain_integrity_ok"] is True


def test_non_list_events_raises() -> None:
    with pytest.raises(ValueError, match="list"):
        seal_audit_chain("invalid")  # type: ignore[arg-type]


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("seal_audit_chain", {"events": EVENTS})
    assert res["plugin_id"] == PLUGIN_ID
    assert res["event_count"] == 3
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
