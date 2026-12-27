"""Tests for acl-matrix-planner plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import acl_matrix_planner as mod


def _base_policy() -> dict:
    return {
        "roles": {
            "editor": ["viewer"],
            "admin": ["editor"],
        },
        "bindings": {
            "alice": ["viewer"],
            "bob": ["editor"],
            "carol": ["admin"],
        },
        "rules": [
            {"id": "r_read", "role": "viewer", "effect": "allow", "action": "docs:read", "resource": "docs/*"},
            {"id": "r_write", "role": "editor", "effect": "allow", "action": "docs:write", "resource": "docs/*"},
            {
                "id": "r_prod_del",
                "role": "admin",
                "effect": "allow",
                "action": "docs:delete",
                "resource": "docs/*",
                "conditions": {"env": "staging"},
            },
            {"id": "r_deny_lock", "role": "editor", "effect": "deny", "action": "docs:write", "resource": "docs/locked/*"},
        ],
    }


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-acl-matrix-planner"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_evaluate_access_inheritance_abac_and_deny_override() -> None:
    pol = _base_policy()
    assert mod.evaluate_access(pol, "bob", "docs:read", "docs/spec")["decision"] == "allow"
    assert mod.evaluate_access(pol, "bob", "docs:write", "docs/locked/plan")["decision"] == "deny"
    assert "r_deny_lock" in mod.evaluate_access(pol, "bob", "docs:write", "docs/locked/plan")["matched_denies"]
    assert mod.evaluate_access(pol, "carol", "docs:delete", "docs/old", {"env": "staging"})["decision"] == "allow"
    assert mod.evaluate_access(pol, "carol", "docs:delete", "docs/old", {"env": "prod"})["decision"] == "deny"
    assert mod.evaluate_access(pol, "alice", "docs:write", "docs/spec")["decision"] == "deny"


def test_audit_policy_grants_redundant_shadowed_wildcard_and_cycle() -> None:
    pol = {
        "roles": {"a": ["b"], "b": ["a"], "child": ["parent"]},
        "bindings": {"u1": ["child"]},
        "rules": [
            {"id": "w1", "role": "parent", "effect": "allow", "action": "*", "resource": "*"},
            {"id": "r1", "role": "child", "effect": "allow", "action": "docs:read", "resource": "docs/a"},
            {"id": "a1", "role": "child", "effect": "allow", "action": "billing:edit", "resource": "acct/*"},
            {"id": "d1", "role": "parent", "effect": "deny", "action": "billing:*", "resource": "acct/*"},
        ],
    }
    audit = mod.audit_policy_grants(pol)
    assert audit["clean"] is False
    assert audit["cycle_count"] >= 1
    assert any(x["rule_id"] == "w1" and x["severity"] == "high" for x in audit["broad_wildcards"])
    assert any(x["rule_id"] == "r1" for x in audit["redundant_grants"])
    assert any(x["rule_id"] == "a1" and x["shadowed_by"] == "d1" for x in audit["shadowed_allows"])


def test_detect_sod_conflicts_roles_and_actions() -> None:
    pol = {
        "roles": {},
        "bindings": {"dave": ["maker", "checker"]},
        "rules": [
            {"id": "m1", "role": "maker", "effect": "allow", "action": "pay:create", "resource": "payments/*"},
            {"id": "c1", "role": "checker", "effect": "allow", "action": "pay:approve", "resource": "payments/*"},
        ],
    }
    sod = [
        {"id": "SOD-1", "name": "No Maker+Checker", "roles": ["maker", "checker"]},
        {"id": "SOD-2", "name": "No Self Approve", "actions": ["pay:create", "pay:approve"], "resource": "payments/123"},
    ]
    res = mod.detect_sod_conflicts(pol, sod)
    assert res["has_conflicts"] is True
    assert res["conflict_count"] == 2


def test_diff_policies_detects_escalation_and_tightening() -> None:
    base = _base_policy()
    target = json.loads(json.dumps(base))
    target["bindings"]["alice"].append("editor")
    target["rules"].append({"id": "r_export", "role": "editor", "effect": "allow", "action": "docs:export", "resource": "docs/*"})
    diff = mod.diff_policies(base, target)
    assert diff["risk_direction"] == "expanded"
    assert "r_export" in diff["escalations"]
    assert diff["binding_changes"][0]["subject"] == "alice"


def test_plan_least_privilege_prunes_unused_grants() -> None:
    pol = _base_policy()
    observed = [
        {"subject": "alice", "action": "docs:read", "resource": "docs/home"},
        {"subject": "bob", "action": "docs:read", "resource": "docs/home"},
    ]
    plan = mod.plan_least_privilege(pol, observed)
    assert plan["used_rule_ids"] == ["r_read"]
    assert set(plan["unused_allow_rules"]) == {"r_write", "r_prod_del"}
    assert any(b["subject"] == "carol" and b["role"] == "admin" for b in plan["unused_bindings"])
    assert plan["reduction_pct"] > 60.0
    assert mod.evaluate_access(plan["pruned_policy"], "alice", "docs:read", "docs/home")["decision"] == "allow"


def test_plan_least_privilege_reports_blocked_observed() -> None:
    pol = _base_policy()
    plan = mod.plan_least_privilege(pol, [{"subject": "alice", "action": "docs:write", "resource": "docs/x"}])
    assert len(plan["blocked_observed"]) == 1


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("evaluate_access", {"policy": {"rules": [{"role": "v", "effect": "maybe", "action": "a", "resource": "r"}]}, "subject": "u", "action": "a", "resource": "r"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"policy": _base_policy(), "subject": "alice", "action": "docs:read", "resource": "docs/index"})
    assert mod.main(["--tool", "evaluate_access", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["decision"] == "allow"
