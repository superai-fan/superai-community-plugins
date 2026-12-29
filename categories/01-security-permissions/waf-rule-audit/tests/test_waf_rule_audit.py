"""Tests for waf-rule-audit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import waf_rule_audit as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-waf-rule-audit"
    assert manifest["slug"] == "waf-rule-audit"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_check_regex_redos() -> None:
    res = mod.check_regex_redos(["^[a-z0-9_-]{1,32}$", "(a+)+$", "(ab|a)+", "foo.*bar.*baz", "[broken"])
    assert res["checked"] == 5
    assert res["flagged_count"] == 4
    cues_1 = {c["cue"] for c in res["results"][1]["cues"]}
    assert "NESTED_QUANTIFIER" in cues_1
    cues_2 = {c["cue"] for c in res["results"][2]["cues"]}
    assert "OVERLAPPING_ALTERNATION" in cues_2
    assert res["results"][4]["valid_syntax"] is False


def test_detect_bypass_and_shadows() -> None:
    rules = [
        {"id": "allow-api", "priority": 10, "action": "allow", "path_prefix": "/api"},
        {"id": "block-admin", "priority": 20, "action": "block", "path_prefix": "/api/admin"},
        {"id": "block-sub", "priority": 30, "action": "block", "path_prefix": "/api/admin/users"},
    ]
    res = mod.detect_bypass_and_shadows(rules)
    assert res["bypass_count"] == 2
    assert res["shadow_count"] == 1


def test_audit_waf_rules_flags_broad_allow_and_redos() -> None:
    rules = [
        {"id": "open-all", "priority": 1, "action": "allow", "path_prefix": "/"},
        {"id": "bad-rx", "priority": 10, "action": "block", "path_prefix": "/search", "field": "query", "pattern": "(a+)+$", "regex": True},
    ]
    res = mod.audit_waf_rules(rules)
    assert res["verdict"] == "block"
    ids = {f["rule_id"] for f in res["findings"]}
    assert {"WAF-BROAD-ALLOW", "WAF-ALLOW-BYPASS", "WAF-REGEX-NESTED_QUANTIFIER"} <= ids


def test_simulate_request_precedence_and_log_skip() -> None:
    rules = [
        {"id": "audit-log", "priority": 5, "action": "log", "path_prefix": "/api"},
        {"id": "block-adm", "priority": 10, "action": "block", "path_prefix": "/api/admin", "methods": ["POST"]},
        {"id": "block-hdr", "priority": 20, "action": "block", "field": "header:x-bad", "pattern": "drop"},
    ]
    blk = mod.simulate_request(rules, {"path": "/api/admin/users", "method": "POST"})
    assert blk["verdict"] == "block"
    assert blk["matched_rule_id"] == "block-adm"

    hdr_blk = mod.simulate_request(rules, {"path": "/ok", "method": "GET", "headers": {"X-Bad": "drop-all"}})
    assert hdr_blk["verdict"] == "block"
    assert hdr_blk["matched_rule_id"] == "block-hdr"

    ok = mod.simulate_request(rules, {"path": "/api/items", "method": "GET"})
    assert ok["verdict"] == "allow"
    assert ok["default_applied"] is True


def test_score_rate_limits() -> None:
    weak = mod.score_rate_limits([
        {"id": "global", "path_prefix": "/", "max_requests": 10000, "window_seconds": 10, "key_by": "global"},
    ])
    ids = {f["rule_id"] for f in weak["findings"]}
    assert {"RL-VERY-HIGH-CEILING", "RL-GLOBAL-KEY", "RL-MISSING-AUTH-CAP"} <= ids

    good = mod.score_rate_limits([
        {"id": "auth", "path_prefix": "/api/login", "max_requests": 10, "window_seconds": 60, "key_by": "ip"},
        {"id": "api", "path_prefix": "/api", "max_requests": 120, "window_seconds": 60, "key_by": "user"},
    ])
    assert good["verdict"] == "pass"
    assert good["score"] == 100


def test_handle_tool_envelope() -> None:
    out = mod.handle_tool("check_regex_redos", {"patterns": ["^ok$"]})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "check_regex_redos"
    assert out["result"]["flagged_count"] == 0


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("score_rate_limits", {"limits": []})["ok"] is False
    assert mod.handle_tool("simulate_request", {"rules": [], "request": "bad"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "check_regex_redos", "--args", json.dumps({"patterns": ["^abc$"]})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["checked"] == 1
    assert mod.main(["--tool", "check_regex_redos", "--args", "{bad"]) == 2
