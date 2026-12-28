"""Unit tests for superai-pager-esc-audit."""

from __future__ import annotations

import pytest

from src.pager_esc_audit import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_escalation_policy,
    detect_escalation_cycles,
    handle_tool_call,
    main,
    render_escalation_audit_md,
    score_bus_factor,
)


def test_healthy_escalation_policy():
    policy = {
        "id": "payments-sre",
        "tiers": [
            {"level": 1, "delay_minutes": 0, "targets": ["alice"]},
            {"level": 2, "delay_minutes": 10, "targets": ["bob", "carol"]},
        ],
    }
    res = audit_escalation_policy(policy)
    assert res["status"] == "healthy"
    assert res["score"] == 100
    assert res["findings"] == []


def test_single_owner_and_missing_backup():
    policy = {
        "id": "solo-service",
        "tiers": [{"level": 1, "delay_minutes": 0, "targets": ["alice"]}],
    }
    res = audit_escalation_policy(policy)
    codes = {f["code"] for f in res["findings"]}
    assert "missing_backup_tier" in codes
    assert "single_owner_spof" in codes
    assert res["status"] == "at_risk"


def test_unreachable_and_duplicate_tier_detection():
    policy = {
        "id": "broken-window",
        "max_escalation_window_minutes": 15,
        "tiers": [
            {"level": 1, "delay_minutes": 0, "targets": ["alice"]},
            {"level": 2, "delay_minutes": 30, "targets": ["alice"]},
        ],
        "num_loops": 5,
    }
    res = audit_escalation_policy(policy)
    codes = {f["code"] for f in res["findings"]}
    assert "unreachable_delay" in codes
    assert "excessive_tier_gap" in codes
    assert "duplicate_only_backup" in codes
    assert "excessive_repeat_loops" in codes


def test_empty_policy_critical():
    res = audit_escalation_policy({"id": "empty-pol", "tiers": []})
    assert res["status"] == "critical"
    assert res["score"] == 0
    assert res["findings"][0]["code"] == "no_tiers"


def test_detect_escalation_cycles_and_dangling():
    policies = [
        {"id": "p-a", "tiers": [{"level": 1, "delay_minutes": 0, "next_policy_id": "p-b"}]},
        {"id": "p-b", "tiers": [{"level": 1, "delay_minutes": 5, "next_policy_id": "p-a"}]},
        {"id": "p-c", "tiers": [{"level": 1, "delay_minutes": 0, "next_policy_id": "p-missing"}]},
    ]
    res = detect_escalation_cycles(policies)
    assert res["has_cycles"] is True
    assert res["cycles"][0][0] == res["cycles"][0][-1]
    assert res["dangling_refs"] == [{"from_policy": "p-c", "missing_policy": "p-missing"}]


def test_score_bus_factor_flags_bottleneck():
    policies = [
        {"id": "p1", "tiers": [{"level": 1, "targets": ["alice"]}]},
        {"id": "p2", "tiers": [{"level": 1, "targets": ["alice", "bob"]}]},
        {"id": "p3", "tiers": [{"level": 1, "targets": ["alice", "carol"]}]},
    ]
    res = score_bus_factor(policies, concentration_threshold_pct=50.0)
    assert res["estimated_bus_factor"] == 1
    assert "p1" in res["single_owner_policies"]
    assert "alice" in res["bottleneck_owners"]


def test_render_escalation_audit_md_contains_sections():
    policies = [
        {"id": "p-a", "tiers": [{"level": 1, "delay_minutes": 0, "targets": ["alice"], "next_policy_id": "p-b"}]},
        {"id": "p-b", "tiers": [{"level": 1, "delay_minutes": 10, "targets": ["bob"], "next_policy_id": "p-a"}]},
    ]
    report = render_escalation_audit_md(policies, title="Q1 Esc Audit")
    assert "# Q1 Esc Audit" in report["markdown"]
    assert "## Circular Escalations" in report["markdown"]
    assert report["has_cycles"] is True


def test_dispatch_validation_and_cli(capsys):
    assert PLUGIN_ID == "superai-pager-esc-audit"
    assert len(TOOL_SPEC) == 4
    with pytest.raises(ValueError):
        detect_escalation_cycles([])
    assert handle_tool_call("unknown_tool", {})["ok"] is False
    assert main(["--list-tools"]) == 0
    assert PLUGIN_ID in capsys.readouterr().out
