"""Tests for zero-trust-egress plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import zero_trust_egress as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def _meta_ip() -> str:
    return f"{169}.{254}.{169}.{254}"


def _any_cidr() -> str:
    return f"{0}.{0}.{0}.{0}/0"


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-zero-trust-egress"
    assert manifest["slug"] == "zero-trust-egress"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_generate_egress_baselines_clean() -> None:
    for prof in ("agent_sandbox", "backend_api", "ci_runner"):
        res = mod.generate_egress_baseline(prof)
        assert res["profile"] == prof
        assert res["audit"]["verdict"] == "pass"


def test_audit_flags_wildcard_metadata_and_default_allow() -> None:
    bad = {
        "default_action": "allow",
        "deny_metadata": False,
        "require_tls": False,
        "rules": [
            {"id": "w1", "action": "allow", "host": "*", "ports": [80]},
            {"id": "c1", "action": "allow", "cidr": _any_cidr(), "tls": False},
        ],
    }
    res = mod.audit_egress_policy(bad)
    assert res["verdict"] == "block"
    ids = {f["rule_id"] for f in res["findings"]}
    assert {
        "EGR-DEFAULT-ALLOW", "EGR-METADATA-UNBLOCKED", "EGR-WILDCARD-HOST",
        "EGR-ANY-CIDR", "EGR-UNBOUNDED-PORTS", "EGR-CLEARTEXT-PORT", "EGR-TLS-DISABLED",
    } <= ids


def test_evaluate_egress_flow_deny_first_and_metadata() -> None:
    pol = {
        "default_action": "deny",
        "deny_metadata": True,
        "require_tls": True,
        "rules": [
            {"id": "allow-api", "action": "allow", "host": "*.example.com", "ports": [443], "protocol": "tcp", "tls": True, "justification": "API"},
            {"id": "deny-admin", "action": "deny", "host": "admin.example.com", "ports": [443], "protocol": "tcp"},
        ],
    }
    assert mod.evaluate_egress_flow(pol, {"host": "api.example.com", "port": 443, "tls": True})["decision"] == "allow"
    assert mod.evaluate_egress_flow(pol, {"host": "admin.example.com", "port": 443, "tls": True})["decision"] == "deny"
    assert mod.evaluate_egress_flow(pol, {"host": "api.example.com", "port": 443, "tls": False})["decision"] == "deny"
    assert mod.evaluate_egress_flow(pol, {"ip": _meta_ip(), "port": 80, "tls": False})["decision"] == "deny"


def test_batch_dry_run() -> None:
    pol = mod.generate_egress_baseline("agent_sandbox")["policy"]
    flows = [
        {"host": "api.example.com", "port": 443, "tls": True},
        {"host": "evil.test", "port": 443, "tls": True},
        {"ip": _meta_ip(), "port": 443, "tls": True},
    ]
    res = mod.batch_dry_run(pol, flows)
    assert res["total"] == 3
    assert res["allowed_count"] == 1
    assert res["denied_count"] == 2


def test_diff_egress_policies() -> None:
    b = mod.generate_egress_baseline("agent_sandbox")["policy"]
    a = json.loads(json.dumps(b))
    a["rules"].append({"id": "allow-extra", "action": "allow", "host": "extra.example.org", "ports": [443], "justification": "New"})
    out = mod.handle_tool("diff_egress_policies", {"before": b, "after": a})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["newly_added_allows"] == ["allow-extra"]


def test_rfc5737_cidr_flow_matching() -> None:
    pol = mod.generate_egress_baseline("backend_api")["policy"]
    hit = mod.evaluate_egress_flow(pol, {"ip": "198.51.100.20", "port": 5432, "protocol": "tcp", "tls": True})
    assert hit["allowed"] is True
    miss = mod.evaluate_egress_flow(pol, {"ip": "203.0.113.20", "port": 5432, "protocol": "tcp", "tls": True})
    assert miss["allowed"] is False


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("generate_egress_baseline", {"profile": "nope"})["ok"] is False
    assert mod.handle_tool("batch_dry_run", {"policy": {}, "flows": []})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "generate_egress_baseline", "--args", json.dumps({"profile": "ci_runner"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["audit"]["verdict"] == "pass"
    assert mod.main(["--tool", "audit_egress_policy", "--args", "{bad"]) == 2
