"""Tests for tailnet-acl-lint."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import tailnet_acl_lint as mod  # noqa: E402

_BAD_POLICY = {
    "groups": {"group:eng": ["alice@example.com"]},
    "tagOwners": {
        "tag:web": ["group:eng"],
        "tag:orphan": ["*"],
    },
    "acls": [
        {"action": "accept", "src": ["*"], "dst": ["*:*"]},
        {"action": "accept", "src": ["group:missing"], "dst": ["tag:unknown:*"]},
    ],
    "ssh": [
        {"action": "accept", "src": ["*"], "dst": ["tag:web"], "users": ["root"]},
    ],
}

_GOOD_POLICY = {
    "groups": {"group:eng": ["alice@example.com", "bob@example.com"]},
    "tagOwners": {"tag:api": ["group:eng"], "tag:db": ["group:eng"]},
    "acls": [
        {"action": "accept", "src": ["group:eng"], "dst": ["tag:api:443"], "proto": "tcp"},
        {"action": "accept", "src": ["tag:api"], "dst": ["tag:db:5432"], "proto": "tcp"},
    ],
    "tests": [
        {"src": "group:eng", "accept": ["tag:api:443"], "deny": ["tag:db:5432"]},
    ],
}


def test_manifest_fields() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == "superai-tailnet-acl-lint"
    assert manifest["category"] == "远程与移动端"
    assert manifest["execution_mode"] == "cloud_mcp"


def test_lint_flags_wildcards_unreachable_and_missing_tests() -> None:
    res = mod.handle_tool("lint_tailnet_acl", {"policy": _BAD_POLICY})
    assert res["ok"] is True
    codes = {f["code"] for f in res["result"]["findings"]}
    assert "OVERBROAD_ALLOW_ALL" in codes
    assert "SHADOWED_RULES" in codes
    assert "WILDCARD_TAG_OWNER" in codes
    assert "UNDEFINED_GROUP" in codes
    assert "UNDEFINED_TAG" in codes
    assert "OVERBROAD_SSH_RULE" in codes
    assert "UNREACHABLE_TAG" in codes
    assert "MISSING_ACL_TESTS" in codes
    assert res["result"]["score"] < 40


def test_lint_scores_good_policy_100() -> None:
    res = mod.lint_tailnet_acl(_GOOD_POLICY)
    assert res["score"] == 100
    assert res["grade"] == "A"
    assert res["finding_count"] == 0


def test_suggest_least_privilege_rewrites_wildcards() -> None:
    simple = {
        "groups": {"group:ops": ["ops@example.com"]},
        "tagOwners": {"tag:svc": ["group:ops"]},
        "acls": [{"action": "accept", "src": ["*"], "dst": ["*:*"]}],
    }
    res = mod.handle_tool("suggest_least_privilege", {"policy": simple, "default_ports": [443, 8443]})
    assert res["ok"] is True
    data = res["result"]
    assert data["rewritten_rule_count"] == 1
    assert data["suggested_acls"][0]["src"] == ["group:ops"]
    assert data["suggested_acls"][0]["dst"] == ["tag:svc:443,8443"]
    assert len(data["starter_tests"]) == 1


def test_simulate_acl_access_group_expansion() -> None:
    allow = mod.handle_tool(
        "simulate_acl_access",
        {"policy": _GOOD_POLICY, "src": "alice@example.com", "dst": "tag:api", "port": 443, "proto": "tcp"},
    )
    assert allow["ok"] is True
    assert allow["result"]["decision"] == "allow"

    deny = mod.simulate_acl_access(_GOOD_POLICY, "alice@example.com", "tag:db", 5432, "tcp")
    assert deny["decision"] == "deny"

    bad_port = mod.handle_tool(
        "simulate_acl_access",
        {"policy": _GOOD_POLICY, "src": "alice@example.com", "dst": "tag:api", "port": 70000},
    )
    assert bad_port["ok"] is False


def test_lint_detects_missing_deny_and_duplicate_rules() -> None:
    pol = {
        "groups": {"group:dev": ["dev@example.com"]},
        "tagOwners": {"tag:app": ["group:dev"]},
        "acls": [
            {"action": "accept", "src": ["group:dev"], "dst": ["tag:app:443"]},
            {"action": "accept", "src": ["group:dev"], "dst": ["tag:app:443"]},
        ],
        "tests": [{"src": "group:dev", "accept": ["tag:app:443"]}],
    }
    codes = {f["code"] for f in mod.lint_tailnet_acl(pol)["findings"]}
    assert "DUPLICATE_ACL_RULE" in codes
    assert "MISSING_DENY_TESTS" in codes


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == mod.PLUGIN_ID
    assert mod.main(["--tool", "bad_tool", "--args", "{}"]) == 1
