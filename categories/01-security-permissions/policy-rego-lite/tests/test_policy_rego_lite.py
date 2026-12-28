"""Tests for policy-rego-lite plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import policy_rego_lite as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def _sample_policy() -> dict:
    return {
        "strategy": "deny_overrides",
        "default_allow": False,
        "rules": [
            {
                "id": "allow-editors",
                "effect": "allow",
                "when": [
                    {"field": "input.role", "op": "in", "value": {"$ref": "data.allowed_roles"}},
                    {"field": "input.action", "op": "eq", "value": "write"},
                ],
            },
            {
                "id": "deny-suspended",
                "effect": "deny",
                "when": [{"field": "input.suspended", "op": "eq", "value": True}],
            },
        ],
    }


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-policy-rego-lite"
    assert manifest["slug"] == "policy-rego-lite"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_evaluate_policy_deny_overrides_and_default_deny() -> None:
    data = {"allowed_roles": ["editor", "admin"]}
    ok = mod.evaluate_policy(_sample_policy(), {"role": "editor", "action": "write", "suspended": False}, data=data)
    assert ok["allow"] is True and ok["winning_rule"] == "allow-editors"

    denied = mod.evaluate_policy(_sample_policy(), {"role": "admin", "action": "write", "suspended": True}, data=data)
    assert denied["allow"] is False and denied["winning_rule"] == "deny-suspended"

    fallback = mod.evaluate_policy(_sample_policy(), {"role": "viewer", "action": "read"}, data=data)
    assert fallback["allow"] is False and fallback["winning_rule"] is None


def test_evaluate_operators_regex_and_numeric() -> None:
    pol = {
        "rules": [
            {
                "id": "high-value",
                "effect": "allow",
                "when": [
                    {"field": "amount", "op": "gte", "value": 100},
                    {"field": "code", "op": "matches", "value": r"^ORD-\d+$"},
                    {"field": "meta.note", "op": "exists", "value": True},
                ],
            }
        ]
    }
    assert mod.evaluate_policy(pol, {"amount": 150, "code": "ORD-42", "meta": {"note": "ok"}})["allow"] is True
    assert mod.evaluate_policy(pol, {"amount": 50, "code": "ORD-42", "meta": {"note": "ok"}})["allow"] is False


def test_run_policy_tests() -> None:
    data = {"allowed_roles": ["editor"]}
    suite = [
        {"name": "editor-can-write", "input": {"role": "editor", "action": "write"}, "expect_allow": True, "expect_rule": "allow-editors"},
        {"name": "guest-denied", "input": {"role": "guest", "action": "write"}, "expect_allow": False},
    ]
    res = mod.run_policy_tests(_sample_policy(), suite, data=data)
    assert res["all_passed"] is True
    assert res["passed"] == 2


def test_detect_rule_conflicts() -> None:
    pol = {
        "rules": [
            {"id": "a1", "effect": "allow", "when": [{"field": "input.role", "op": "eq", "value": "ops"}]},
            {"id": "d1", "effect": "deny", "when": [{"field": "input.role", "op": "eq", "value": "ops"}]},
            {"id": "a2", "effect": "allow", "when": [{"field": "input.role", "op": "eq", "value": "ops"}]},
        ]
    }
    res = mod.detect_rule_conflicts(pol)
    assert res["conflict_count"] == 1
    assert set(res["conflicts"][0]["rule_ids"]) == {"a1", "d1", "a2"}


def test_explain_decision() -> None:
    out = mod.handle_tool("explain_decision", {
        "policy": _sample_policy(),
        "input": {"role": "editor", "action": "write"},
        "data": {"allowed_roles": ["editor"]},
    })
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert "Decision: ALLOW" in out["result"]["explanation"]


def test_validate_policy_bundle() -> None:
    bad = {"strategy": "random", "rules": [{"id": "", "effect": "maybe", "when": [{"field": "x", "op": "nope"}]}]}
    res = mod.validate_policy_bundle(bad)
    assert res["valid"] is False
    assert len(res["errors"]) >= 3


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("evaluate_policy", {"policy": {"rules": "bad"}, "input": {}})["ok"] is False
    assert mod.handle_tool("run_policy_tests", {"policy": {"rules": []}, "tests": []})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"policy": {"rules": [{"id": "r1", "effect": "allow", "when": [{"field": "k", "op": "eq", "value": 1}]}]}, "input": {"k": 1}})
    assert mod.main(["--tool", "evaluate_policy", "--args", args]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["allow"] is True
    assert mod.main(["--tool", "evaluate_policy", "--args", "{bad"]) == 2
