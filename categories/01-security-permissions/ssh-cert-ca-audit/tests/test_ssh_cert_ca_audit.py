"""Tests for ssh-cert-ca-audit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import ssh_cert_ca_audit as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def _good_cert() -> dict:
    return {
        "key_id": "alice@example.com-20260301",
        "serial": 42,
        "type": "user",
        "algorithm": "ssh-ed25519",
        "principals": ["deploy"],
        "valid_after": "2026-03-01T08:00:00Z",
        "valid_before": "2026-03-01T16:00:00Z",
        "critical_options": {"source-address": "198.51.100.0/24"},
        "extensions": ["permit-pty"],
    }


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-ssh-cert-ca-audit"
    assert manifest["slug"] == "ssh-cert-ca-audit"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_audit_healthy_cert_passes() -> None:
    res = mod.audit_ssh_certificate(_good_cert(), as_of="2026-03-01T10:00:00Z", max_ttl_hours=24)
    assert res["verdict"] == "pass"
    assert res["compliance_score"] == 100
    assert res["ttl_hours"] == 8.0


def test_audit_bad_cert_flags_weak_alg_root_and_extensions() -> None:
    bad = {
        "key_id": "",
        "type": "user",
        "algorithm": "ssh-dss",
        "principals": ["root", "*"],
        "valid_after": "2025-01-01T00:00:00Z",
        "valid_before": "2025-12-01T00:00:00Z",
        "critical_options": {},
        "extensions": ["permit-agent-forwarding"],
    }
    res = mod.audit_ssh_certificate(bad, as_of="2026-03-01T00:00:00Z")
    assert res["verdict"] == "block"
    ids = {f["rule_id"] for f in res["findings"]}
    assert {
        "SSH-MISSING-KEY-ID", "SSH-WEAK-ALG", "SSH-EXPIRED", "SSH-EXCESSIVE-TTL",
        "SSH-WILDCARD-PRINCIPAL", "SSH-ROOT-PRINCIPAL", "SSH-NO-SOURCE-ADDRESS", "SSH-RISKY-EXTENSIONS",
    } <= ids


def test_audit_ca_policy_and_baselines() -> None:
    weak = mod.audit_ca_policy({"max_ttl_hours": 0, "allowed_algorithms": ["ssh-dss"], "deny_root_principal": False})
    assert weak["verdict"] == "block"

    for tier in ("bastion", "prod"):
        base = mod.generate_ca_baseline(tier)
        assert base["audit"]["verdict"] == "pass"


def test_check_principal_access() -> None:
    cert = _good_cert()
    ok = mod.check_principal_access(cert, "deploy", source_ip="198.51.100.25", as_of="2026-03-01T10:00:00Z")
    assert ok["allowed"] is True

    bad_ip = mod.check_principal_access(cert, "deploy", source_ip="203.0.113.10", as_of="2026-03-01T10:00:00Z")
    assert bad_ip["allowed"] is False

    bad_pr = mod.check_principal_access(cert, "root", source_ip="198.51.100.25", as_of="2026-03-01T10:00:00Z")
    assert bad_pr["allowed"] is False


def test_score_cert_fleet() -> None:
    certs = [_good_cert(), {**_good_cert(), "algorithm": "ssh-dss"}]
    out = mod.handle_tool("score_cert_fleet", {"certificates": certs, "as_of": "2026-03-01T10:00:00Z"})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["verdict_counts"]["pass"] == 1
    assert out["result"]["verdict_counts"]["block"] == 1


def test_check_principal_access_expired_and_open_cidr() -> None:
    cert = {**_good_cert(), "critical_options": {"source-address": f"{0}.{0}.{0}.{0}/0"}}
    expired = mod.check_principal_access(cert, "deploy", as_of="2026-03-02T00:00:00Z")
    assert expired["allowed"] is False
    audit = mod.audit_ssh_certificate(cert, as_of="2026-03-01T10:00:00Z")
    assert any(f["rule_id"] == "SSH-OPEN-SOURCE-ADDRESS" for f in audit["findings"])


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("generate_ca_baseline", {"tier": "nope"})["ok"] is False
    assert mod.handle_tool("score_cert_fleet", {"certificates": []})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "generate_ca_baseline", "--args", json.dumps({"tier": "prod"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["audit"]["verdict"] == "pass"
    assert mod.main(["--tool", "audit_ca_policy", "--args", "{bad"]) == 2
