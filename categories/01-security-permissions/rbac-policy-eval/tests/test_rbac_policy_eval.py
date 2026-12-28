"""Tests for rbac-policy-eval plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import rbac_policy_eval as mod


def _sample_policy() -> dict:
    return {
        "deny_overrides": True,
        "roles": {
            "viewer": {
                "permissions": [{"actions": ["doc:read"], "resources": ["doc:*"]}],
            },
            "editor": {
                "inherits": ["viewer"],
                "permissions": [{"actions": ["doc:write"], "resources": ["doc:team/*"]}],
            },
        },
        "rules": [
            {
                "id": "allow-prod-deploy-low-risk",
                "effect": "allow",
                "roles": ["editor"],
                "actions": ["tool:deploy"],
                "resources": ["svc:demo"],
                "conditions": [
                    {"attr": "context.env", "op": "in", "value": ["staging", "dev"]},
                    {"attr": "context.risk_score", "op": "lte", "value": 3},
                ],
            },
            {
                "id": "deny-secret-docs",
                "effect": "deny",
                "roles": ["*"],
                "actions": ["doc:*"],
                "resources": ["doc:secret/*"],
            },
        ],
    }


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID == "superai-rbac-policy-eval"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "安全与权限"
    assert manifest["zero_trust_verified"] is True


def test_role_inheritance_and_default_deny() -> None:
    pol = _sample_policy()
    allow = mod.evaluate_access(
        {"subject": "agent-1", "roles": ["editor"], "action": "doc:read", "resource": "doc:team/a"},
        pol,
    )
    assert allow["decision"] == "allow"
    assert "viewer" in allow["resolved_roles"]

    deny = mod.evaluate_access(
        {"subject": "agent-1", "roles": ["viewer"], "action": "doc:delete", "resource": "doc:team/a"},
        pol,
    )
    assert deny["decision"] == "deny"
    assert deny["matched_rule"] is None


def test_explicit_deny_overrides_allow() -> None:
    res = mod.evaluate_access(
        {"subject": "agent-2", "roles": ["viewer"], "action": "doc:read", "resource": "doc:secret/key"},
        _sample_policy(),
    )
    assert res["decision"] == "deny"
    assert res["matched_rule"] == "deny-secret-docs"
    assert len(res["decision_trace"]) > 0


def test_abac_conditions_pass_and_fail() -> None:
    pol = _sample_policy()
    ok = mod.evaluate_access(
        {
            "subject": "agent-3",
            "roles": ["editor"],
            "action": "tool:deploy",
            "resource": "svc:demo",
            "context": {"env": "staging", "risk_score": 2},
        },
        pol,
    )
    assert ok["decision"] == "allow"
    assert ok["matched_rule"] == "allow-prod-deploy-low-risk"

    blocked = mod.evaluate_access(
        {
            "subject": "agent-3",
            "roles": ["editor"],
            "action": "tool:deploy",
            "resource": "svc:demo",
            "context": {"env": "prod", "risk_score": 2},
        },
        pol,
    )
    assert blocked["decision"] == "deny"


def test_validate_policy_detects_cycle_and_wildcard() -> None:
    bad = {
        "roles": {"a": {"inherits": ["b"]}, "b": {"inherits": ["a"]}},
        "rules": [
            {"id": "dup", "effect": "allow", "actions": ["*"], "resources": ["*"]},
            {"id": "dup", "effect": "maybe", "actions": ["x"], "resources": ["y"],
             "conditions": [{"attr": "context.x", "op": "bogus", "value": 1}]},
        ],
    }
    res = mod.validate_policy(bad)
    assert res["valid"] is False
    codes = {e["code"] for e in res["errors"]}
    assert {"POL-002", "POL-005", "POL-006", "POL-007"}.issubset(codes)
    assert any(w["code"] == "POL-LP-001" for w in res["warnings"])


def test_batch_evaluate_and_errors() -> None:
    reqs = [
        {"subject": "u1", "roles": ["viewer"], "action": "doc:read", "resource": "doc:1"},
        {"subject": "u2", "roles": ["viewer"], "action": "doc:write", "resource": "doc:1"},
    ]
    res = mod.batch_evaluate(reqs, _sample_policy())
    assert res["total"] == 2
    assert res["summary"] == {"allow": 1, "deny": 1}
    assert mod.handle_tool("evaluate_access", {"request": {}, "policy": {}})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 3
    assert mod.main(["--tool", "validate_policy", "--args", json.dumps({"policy": _sample_policy()})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["valid"] is True
