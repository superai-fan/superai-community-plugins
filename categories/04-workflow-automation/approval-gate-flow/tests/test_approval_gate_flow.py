"""Tests for approval-gate-flow plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import approval_gate_flow as mod


def _seq_policy() -> dict:
    return {
        "mode": "sequential",
        "stages": [
            {
                "id": "lead",
                "rule": "any",
                "approvers": ["alice", "bob"],
                "escalation_timeout_min": 30,
                "escalate_to": ["vp-eng"],
            },
            {
                "id": "sec",
                "rule": "quorum",
                "quorum": 2,
                "approvers": ["carol", "dave", "erin"],
                "escalation_timeout_min": 60,
                "escalate_to": ["ciso"],
            },
        ],
    }


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-approval-gate-flow"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_validate_policy_valid_and_invalid() -> None:
    ok = mod.validate_policy(_seq_policy())
    assert ok["valid"] is True
    assert ok["stage_count"] == 2

    bad = mod.validate_policy({
        "mode": "ring",
        "stages": [
            {"id": "s1", "rule": "quorum", "quorum": 5, "approvers": ["a", "b"]},
            {"id": "s1", "rule": "any", "approvers": []},
        ],
    })
    assert bad["valid"] is False
    assert len(bad["errors"]) >= 4


def test_sequential_approval_flow_locks_until_prior_approved() -> None:
    actions = [
        {"actor": "carol", "stage": "sec", "decision": "approve", "t_min": 5},
        {"actor": "alice", "stage": "lead", "decision": "approve", "t_min": 10},
        {"actor": "carol", "stage": "sec", "decision": "approve", "t_min": 15},
        {"actor": "dave", "stage": "sec", "decision": "approve", "t_min": 20},
    ]
    res = mod.evaluate_gate(_seq_policy(), requester="frank", actions=actions, now_min=25)
    assert res["status"] == "approved"
    assert res["accepted_action_count"] == 3
    assert res["rejected_action_count"] == 1
    assert res["action_events"][0]["reason"] == "stage_locked_waiting_prior"


def test_conflict_of_interest_blocks_self_approval() -> None:
    actions = [
        {"actor": "alice", "stage": "lead", "decision": "approve", "t_min": 2},
        {"actor": "bob", "stage": "lead", "decision": "approve", "t_min": 5},
    ]
    res = mod.evaluate_gate(_seq_policy(), requester="alice", actions=actions)
    assert len(res["coi_violations"]) == 1
    assert res["stage_results"][0]["status"] == "approved"


def test_delegation_and_duplicate_vote_prevention() -> None:
    delegations = {"carol": ["grace"]}
    actions = [
        {"actor": "alice", "stage": "lead", "decision": "approve", "t_min": 1},
        {"actor": "grace", "stage": "sec", "on_behalf_of": "carol", "decision": "approve", "t_min": 5},
        {"actor": "carol", "stage": "sec", "decision": "approve", "t_min": 6},
        {"actor": "mallory", "stage": "sec", "on_behalf_of": "dave", "decision": "approve", "t_min": 7},
    ]
    res = mod.evaluate_gate(_seq_policy(), requester="frank", actions=actions, delegations=delegations)
    assert res["status"] == "pending"
    reasons = [e["reason"] for e in res["action_events"]]
    assert "duplicate_vote" in reasons
    assert "unauthorized_delegate" in reasons


def test_parallel_mode_and_rejection_veto() -> None:
    policy = {
        "mode": "parallel",
        "stages": [
            {"id": "finance", "rule": "all", "approvers": ["f1", "f2"]},
            {"id": "legal", "rule": "any", "approvers": ["l1"]},
        ],
    }
    res = mod.evaluate_gate(
        policy,
        requester="ops",
        actions=[{"actor": "l1", "stage": "legal", "decision": "reject", "t_min": 4}],
    )
    assert res["status"] == "rejected"


def test_check_escalations_overdue() -> None:
    esc = mod.check_escalations(
        _seq_policy(),
        requester="frank",
        actions=[{"actor": "alice", "stage": "lead", "decision": "approve", "t_min": 10}],
        now_min=80,
    )
    assert esc["has_escalations"] is True
    assert esc["escalations"][0]["stage"] == "sec"
    assert esc["escalations"][0]["overdue_min"] == 10.0
    assert esc["escalations"][0]["escalate_to"] == ["ciso"]


def test_build_audit_log_hash_chain_deterministic() -> None:
    actions = [{"actor": "alice", "stage": "lead", "decision": "approve", "t_min": 3}]
    a = mod.build_audit_log(_seq_policy(), requester="frank", actions=actions, now_min=10)
    b = mod.build_audit_log(_seq_policy(), requester="frank", actions=actions, now_min=10)
    assert a["head_hash"] == b["head_hash"]
    assert a["entries"][0]["prev_hash"] == "0" * 64
    assert a["entries"][1]["prev_hash"] == a["entries"][0]["entry_hash"]


def test_simulate_approval_path_blockers() -> None:
    sim = mod.simulate_approval_path(
        _seq_policy(),
        requester="frank",
        actions=[{"actor": "alice", "stage": "lead", "decision": "approve", "t_min": 1}],
    )
    assert sim["status"] == "pending"
    assert sim["total_remaining_approvals"] == 2
    assert sim["next_blockers"][0]["stage"] == "sec"
    assert sim["next_blockers"][0]["unlocked"] is True


def test_cli_and_error_handling(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"policy": _seq_policy()})
    assert mod.main(["--tool", "validate_policy", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["valid"] is True

    assert mod.main(["--tool", "validate_policy", "--args", "{bad"]) == 2
