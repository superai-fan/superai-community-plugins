"""Unit tests for tool-sandbox-policy plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_tool_chain,
    build_hitl_checklist,
    diff_policies,
    evaluate_capabilities,
    handle_tool_call,
)
from src.tool_sandbox_policy import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-tool-sandbox-policy"
    assert {t["name"] for t in TOOL_SPEC} == {
        "evaluate_capabilities",
        "analyze_tool_chain",
        "build_hitl_checklist",
        "diff_policies",
    }


def test_evaluate_capabilities_allow_and_least_privilege():
    policy = {
        "allowed_scopes": ["fs:read", "memory:read", "memory:write"],
        "denied_scopes": ["proc:spawn", "secret:read"],
        "max_risk_level": "medium",
        "resource_prefixes": ["workspace:/reports/"],
        "host_allowlist": ["api.example.org"],
    }
    res = evaluate_capabilities(
        requested_scopes=["fs:read", "memory:read", "memory:write"],
        used_scopes=["fs:read"],
        policy=policy,
        target_resources=["workspace:/reports/q1.md"],
        target_hosts=["api.example.org"],
    )
    assert res["decision"] == "allow"
    assert res["recommended_least_privilege_scopes"] == ["fs:read"]
    assert set(res["unused_scopes"]) == {"memory:read", "memory:write"}


def test_evaluate_capabilities_denies_violations_and_wildcards():
    policy = {
        "allowed_scopes": ["fs:*"],
        "denied_scopes": ["proc:spawn"],
        "max_risk_level": "medium",
        "read_only_mode": True,
        "resource_prefixes": ["workspace:/public/"],
        "host_allowlist": ["docs.example.org"],
    }
    res = evaluate_capabilities(
        requested_scopes=["fs:*", "fs:write", "proc:spawn"],
        policy=policy,
        target_resources=["workspace:/private/note.md"],
        target_hosts=["untrusted.example.net"],
    )
    assert res["decision"] == "deny"
    codes = {v["code"] for v in res["violations"]}
    assert "DENIED_SCOPE" in codes
    assert "READ_ONLY_VIOLATION" in codes
    assert "RESOURCE_OUT_OF_SCOPE" in codes
    assert "HOST_NOT_ALLOWLISTED" in codes
    assert any(w["code"] == "WILDCARD_SCOPE" for w in res["warnings"])


def test_analyze_tool_chain_detects_taint_exfil_and_escalation():
    steps = [
        {"id": "s1", "tool": "fetch_doc", "scopes": ["net:ingress"], "outputs": ["doc"], "produces_taint": ["untrusted_input"]},
        {"id": "s2", "tool": "read_token", "scopes": ["secret:read"], "outputs": ["tok"]},
        {"id": "s3", "tool": "run_job", "scopes": ["proc:spawn"], "inputs": ["doc"], "outputs": ["res"]},
        {"id": "s4", "tool": "send_hook", "scopes": ["ext:webhook"], "inputs": ["tok", "res"]},
    ]
    res = analyze_tool_chain(steps)
    assert res["chain_safe"] is False
    assert res["highest_finding_severity"] == "critical"
    rules = {f["rule"] for f in res["findings"]}
    assert "UNTRUSTED_TO_PROCESS" in rules
    assert "SENSITIVE_EXFIL_PATH" in rules


def test_analyze_tool_chain_safe_flow():
    steps = [
        {"id": "s1", "tool": "read_mem", "scopes": ["memory:read"], "outputs": ["ctx"]},
        {"id": "s2", "tool": "notify", "scopes": ["ui:notify"], "inputs": ["ctx"]},
    ]
    res = analyze_tool_chain(steps)
    assert res["chain_safe"] is True
    assert res["finding_count"] == 0


def test_build_hitl_checklist_tiers_and_guardrails():
    tools = [
        {"name": "notify_user", "scopes": ["ui:notify"], "reversible": True, "blast_radius": "local"},
        {"name": "read_data", "scopes": ["db:read"], "reversible": True, "blast_radius": "team"},
        {"name": "write_report", "scopes": ["fs:write"], "reversible": True, "blast_radius": "team"},
        {"name": "rotate_secret", "scopes": ["secret:read", "policy:write"], "reversible": False, "blast_radius": "org"},
        {"name": "dangerous_hook", "scopes": ["ext:webhook"], "reversible": False, "blast_radius": "global"},
    ]
    findings = [{"tool": "dangerous_hook", "rule": "SENSITIVE_EXFIL_PATH", "severity": "critical", "mitigation": "redact payload"}]
    res = build_hitl_checklist(tools, chain_findings=findings, default_ttl_minutes=20)
    tiers = {item["tool"]: item["approval_tier"] for item in res["checklist"]}
    assert tiers["notify_user"] == "auto_allow"
    assert tiers["read_data"] == "log_and_allow"
    assert tiers["write_report"] == "hitl_confirm"
    assert tiers["rotate_secret"] == "dual_control"
    assert tiers["dangerous_hook"] == "block"
    assert res["requires_human_review"] is True


def test_diff_policies_detects_permission_creep():
    base = {
        "allowed_scopes": ["fs:read", "memory:read"],
        "denied_scopes": ["proc:spawn"],
        "max_risk_level": "medium",
        "read_only_mode": True,
        "host_allowlist": ["api.example.org"],
    }
    same = diff_policies(base, dict(base))
    assert same["verdict"] == "approved"
    assert same["net_risk_delta"] == 0

    cand_review = {
        "allowed_scopes": ["fs:read", "memory:read", "fs:write"],
        "denied_scopes": ["proc:spawn"],
        "max_risk_level": "high",
        "read_only_mode": True,
        "host_allowlist": ["api.example.org"],
    }
    res_review = diff_policies(base, cand_review)
    assert res_review["verdict"] == "review_required"

    cand_reject = {
        "allowed_scopes": ["fs:*"],
        "denied_scopes": [],
        "max_risk_level": "critical",
        "read_only_mode": False,
        "host_allowlist": ["*.example.org"],
    }
    res_reject = diff_policies(base, cand_reject)
    assert res_reject["verdict"] == "rejected"
    codes = {s["code"] for s in res_reject["creep_signals"]}
    assert "WILDCARD_ADDED" in codes
    assert "DENY_RULE_REMOVED" in codes
    assert "READ_ONLY_DISABLED" in codes


def test_handle_tool_call_and_errors():
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("invalid_tool", {})
    with pytest.raises(ValueError, match="max_risk_level"):
        evaluate_capabilities(["fs:read"], {"max_risk_level": "extreme"})
    res = handle_tool_call("diff_policies", {"baseline_policy": {"allowed_scopes": ["fs:read"]}, "candidate_policy": {"allowed_scopes": ["fs:read"]}})
    assert res["verdict"] == "approved"


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"steps": [{"id": "s1", "tool": "ok", "scopes": ["memory:read"]}]})
    assert main(["--tool", "analyze_tool_chain", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["chain_safe"] is True
