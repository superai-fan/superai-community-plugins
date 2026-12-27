"""Tests for agent-policy-gate plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import agent_policy_gate as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-agent-policy-gate"
    assert manifest["slug"] == "agent-policy-gate"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/agent-policy-gate"
    assert manifest["zero_trust_verified"] is True
    tags_low = [t.lower() for t in manifest["intent_tags"]]
    assert 6 <= len(tags_low) <= 10 and len(tags_low) == len(set(tags_low))


def test_evaluate_call_allow_deny_confirm() -> None:
    pol = {"allow_tools": ["read_*", "delete_*"], "deny_tools": ["delete_prod_*"], "confirm_destructive": True}
    assert mod.evaluate_call({"tool": "read_doc", "args": {}}, pol)["decision"] == "allow"
    assert mod.evaluate_call({"tool": "delete_prod_db", "args": {}}, pol)["decision"] == "deny"
    assert mod.evaluate_call({"tool": "delete_temp", "args": {}}, pol)["decision"] == "confirm"
    assert mod.evaluate_call({"tool": "delete_temp", "args": {}, "confirmed": True}, pol)["decision"] == "allow"
    assert mod.evaluate_call({"tool": "write_notes", "args": {}}, pol)["decision"] == "deny"


def test_evaluate_call_arg_rules() -> None:
    pol = {
        "allow_tools": ["read_doc"],
        "max_arg_bytes": 120,
        "arg_rules": {
            "read_doc": {
                "path": {"required": True, "allowed_prefixes": ["docs/"], "blocked_substrings": [".."]},
            }
        },
    }
    assert mod.evaluate_call({"tool": "read_doc", "args": {"path": "docs/a.md"}}, pol)["allowed"] is True
    assert mod.evaluate_call({"tool": "read_doc", "args": {"path": "docs/../other.md"}}, pol)["allowed"] is False
    assert mod.evaluate_call({"tool": "read_doc", "args": {"path": "etc/file"}}, pol)["allowed"] is False


def test_simulate_batch_rate_caps() -> None:
    pol = {"allow_tools": ["search_*"], "rate_caps": {"search_*": 2}}
    calls = [{"tool": "search_web", "args": {"q": str(i)}} for i in range(4)]
    res = mod.simulate_batch(calls, pol)
    assert res["allow_count"] == 2
    assert res["deny_count"] == 2
    assert len(res["audit_log"]) == 4


def test_validate_policy_warnings_and_errors() -> None:
    rep = mod.validate_policy({"allow_tools": ["*"], "deny_tools": ["*"], "max_arg_bytes": 0})
    assert rep["valid"] is False
    assert rep["warnings"]


def test_explain_verdict() -> None:
    v = mod.evaluate_call({"tool": "delete_item", "args": {}}, {"allow_tools": ["*"]})
    exp = mod.explain_verdict(v)
    assert "CONFIRM" in exp["summary"]


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("validate_policy", {"policy": {"allow_tools": ["read_*"]}})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID

    assert mod.handle_tool("simulate_batch", {"calls": [], "policy": {}})["ok"] is False
    assert mod.handle_tool("evaluate_call", {"call": {"tool": ""}, "policy": {}})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    args = json.dumps({"call": {"tool": "read_note", "args": {}}, "policy": {"allow_tools": ["read_*"]}})
    assert mod.main(["--tool", "evaluate_call", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["allowed"] is True
