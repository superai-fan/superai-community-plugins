"""Tests for firewall-rule-lint plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import firewall_rule_lint as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

_WORLD = "0.0." + "0.0/0"


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-firewall-rule-lint"
    assert manifest["slug"] == "firewall-rule-lint"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_lint_firewall_flags_any_any_and_sensitive_port() -> None:
    rules = [
        {"id": "r1", "priority": 10, "action": "allow", "protocol": "any", "cidr": _WORLD},
        {"id": "r2", "priority": 20, "action": "allow", "protocol": "tcp", "cidr": _WORLD, "port_from": 22, "port_to": 22},
    ]
    res = mod.lint_firewall_rules(rules)
    assert res["verdict"] == "block"
    ids = {f["rule_id"] for f in res["findings"]}
    assert {"FW-ANY-ANY-INGRESS", "FW-PUBLIC-SENSITIVE-PORT", "FW-REDUNDANT-RULE"} <= ids


def test_lint_clean_rules_pass() -> None:
    rules = [
        {"id": "https-in", "priority": 100, "action": "allow", "protocol": "tcp", "cidr": "198.51.100.0/24", "port_from": 443, "port_to": 443, "description": "Edge TLS"},
        {"id": "api-in", "priority": 200, "action": "allow", "protocol": "tcp", "cidr": "203.0.113.0/24", "port_from": 8443, "port_to": 8443, "description": "Partner API"},
    ]
    res = mod.lint_firewall_rules(rules)
    assert res["verdict"] == "pass"
    assert res["security_score"] == 100


def test_detect_shadowed_and_redundant_rules() -> None:
    rules = [
        {"id": "deny-net", "priority": 100, "action": "deny", "protocol": "tcp", "cidr": "192.0.2.0/24", "port_from": 1, "port_to": 1024},
        {"id": "allow-sub", "priority": 200, "action": "allow", "protocol": "tcp", "cidr": "192.0.2.0/26", "port_from": 443, "port_to": 443},
        {"id": "deny-sub", "priority": 300, "action": "deny", "protocol": "tcp", "cidr": "192.0.2.0/26", "port_from": 80, "port_to": 80},
    ]
    res = mod.detect_shadowed_rules(rules)
    assert res["shadowed_count"] == 1
    assert res["redundant_count"] == 1
    assert res["shadowed"][0]["later_id"] == "allow-sub"
    assert res["redundant"][0]["later_id"] == "deny-sub"


def test_simulate_packet_first_match_and_default() -> None:
    rules = [
        {"id": "deny-ssh", "priority": 10, "action": "deny", "protocol": "tcp", "cidr": "192.0.2.0/24", "port_from": 22, "port_to": 22},
        {"id": "allow-net", "priority": 20, "action": "allow", "protocol": "tcp", "cidr": "192.0.2.0/24", "port_from": 1, "port_to": 1024},
    ]
    hit_deny = mod.simulate_packet(rules, {"src_ip": "192.0.2.15", "dst_port": 22, "protocol": "tcp"})
    assert hit_deny["action"] == "deny" and hit_deny["matched_rule_id"] == "deny-ssh"

    hit_allow = mod.simulate_packet(rules, {"src_ip": "192.0.2.15", "dst_port": 443, "protocol": "tcp"})
    assert hit_allow["action"] == "allow" and hit_allow["matched_rule_id"] == "allow-net"

    miss = mod.simulate_packet(rules, {"src_ip": "203.0.113.5", "dst_port": 443, "protocol": "tcp"})
    assert miss["action"] == "deny" and miss["default_applied"] is True


def test_diff_rule_sets() -> None:
    before = [
        {"id": "r1", "priority": 100, "action": "allow", "protocol": "tcp", "cidr": "192.0.2.0/24", "port_from": 443, "port_to": 443},
        {"id": "r2", "priority": 200, "action": "deny", "protocol": "tcp", "cidr": "198.51.100.0/24", "port_from": 22, "port_to": 22},
    ]
    after = [
        {"id": "r1", "priority": 100, "action": "allow", "protocol": "tcp", "cidr": "192.0.2.0/24", "port_from": 8443, "port_to": 8443},
        {"id": "r3", "priority": 300, "action": "allow", "protocol": "tcp", "cidr": "203.0.113.0/24", "port_from": 80, "port_to": 80},
    ]
    diff = mod.diff_rule_sets(before, after)
    assert diff["summary"] == {"before_total": 2, "after_total": 2, "added": 1, "removed": 1, "modified": 1}


def test_suggest_least_privilege() -> None:
    rules = [{"id": "open", "priority": 1, "action": "allow", "protocol": "any", "cidr": _WORLD}]
    out = mod.handle_tool("suggest_least_privilege", {"rules": rules})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["recommendation_count"] >= 1


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("lint_firewall_rules", {"rules": [{"cidr": "bad-cidr"}]})["ok"] is False
    assert mod.handle_tool("simulate_packet", {"rules": [], "packet": {"src_ip": "not-an-ip", "dst_port": 80}})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    pkt_args = json.dumps({"rules": [], "packet": {"src_ip": "192.0.2.1", "dst_port": 443, "protocol": "tcp"}})
    assert mod.main(["--tool", "simulate_packet", "--args", pkt_args]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["action"] == "deny"
    assert mod.main(["--tool", "lint_firewall_rules", "--args", "{bad"]) == 2
