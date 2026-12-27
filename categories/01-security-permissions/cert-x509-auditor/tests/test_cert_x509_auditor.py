"""Tests for cert-x509-auditor plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import cert_x509_auditor as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def _healthy_leaf() -> dict:
    return {
        "subject": "CN=api.example.com",
        "issuer": "CN=Example Intermediate CA",
        "is_ca": False,
        "not_before": "2026-01-01T00:00:00Z",
        "not_after": "2026-06-01T00:00:00Z",
        "key_type": "ECDSA",
        "key_bits": 256,
        "signature_alg": "ecdsa-with-SHA256",
        "san_dns": ["api.example.com", "*.svc.example.com"],
        "aki": "AA:BB",
    }


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-cert-x509-auditor"
    assert manifest["slug"] == "cert-x509-auditor"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_match_san_hostname_rfc6125() -> None:
    assert mod.match_san_hostname("api.example.com", ["*.example.com"])["matched"] is True
    assert mod.match_san_hostname("a.b.example.com", ["*.example.com"])["matched"] is False
    assert mod.match_san_hostname("example.com", ["*.example.com"])["matched"] is False
    assert mod.match_san_hostname("api.example.com", ["api.example.com"])["match_type"] == "exact"
    broad = mod.match_san_hostname("foo.com", ["*.com"])
    assert broad["matched"] is False
    assert broad["warnings"]


def test_audit_healthy_leaf_passes() -> None:
    res = mod.audit_certificate(_healthy_leaf(), as_of="2026-03-01T00:00:00Z", hostname="api.example.com")
    assert res["verdict"] == "pass"
    assert res["health_score"] == 100
    assert res["san_check"]["matched"] is True


def test_audit_weak_expired_and_mismatched_leaf() -> None:
    bad = {
        "subject": "CN=legacy.test",
        "issuer": "CN=legacy.test",
        "is_ca": False,
        "not_before": "2024-01-01T00:00:00Z",
        "not_after": "2025-12-01T00:00:00Z",
        "key_type": "RSA",
        "key_bits": 1024,
        "signature_alg": "sha1WithRSAEncryption",
        "san_dns": [],
    }
    res = mod.audit_certificate(bad, as_of="2026-03-01T00:00:00Z", hostname="api.example.com")
    assert res["verdict"] == "block"
    ids = {f["id"] for f in res["findings"]}
    assert {
        "CERT-SELF-SIGNED-LEAF", "CERT-EXPIRED", "CERT-EXCESSIVE-LIFETIME",
        "CERT-WEAK-KEY", "CERT-WEAK-SIG-ALG", "CERT-MISSING-SAN", "CERT-HOSTNAME-MISMATCH",
    } <= ids


def test_verify_chain_valid_and_broken() -> None:
    leaf = _healthy_leaf()
    inter = {
        "subject": "CN=Example Intermediate CA",
        "issuer": "CN=Example Root CA",
        "is_ca": True,
        "not_before": "2025-01-01T00:00:00Z",
        "not_after": "2030-01-01T00:00:00Z",
        "key_type": "ECDSA",
        "key_bits": 384,
        "signature_alg": "ecdsa-with-SHA384",
        "ski": "AA:BB",
    }
    ok = mod.verify_chain([leaf, inter], trusted_roots=["CN=Example Root CA"], as_of="2026-03-01T00:00:00Z")
    assert ok["verdict"] == "pass"
    assert ok["root_trusted"] is True

    bad_inter = dict(inter, subject="CN=Wrong CA", ski="CC:DD", is_ca=False)
    broken = mod.verify_chain([leaf, bad_inter], trusted_roots=["CN=Other Root"], as_of="2026-03-01T00:00:00Z")
    assert broken["verdict"] == "block"
    ids = {f["id"] for f in broken["findings"]}
    assert {"CHAIN-NON-CA-ISSUER", "CHAIN-BROKEN-LINK", "CHAIN-KEYID-MISMATCH", "CHAIN-UNTRUSTED-ROOT"} <= ids


def test_score_expiry_batch_ranking() -> None:
    certs = [
        {**_healthy_leaf(), "id": "healthy", "not_after": "2026-09-01T00:00:00Z"},
        {**_healthy_leaf(), "id": "soon", "not_after": "2026-03-05T00:00:00Z"},
        {**_healthy_leaf(), "id": "expired", "not_after": "2026-02-01T00:00:00Z"},
    ]
    res = mod.score_expiry_batch(certs, as_of="2026-03-01T00:00:00Z")
    assert res["total"] == 3
    assert [r["id"] for r in res["ranked"]] == ["expired", "soon", "healthy"]


def test_generate_renewal_checklist() -> None:
    cert = {**_healthy_leaf(), "key_type": "RSA", "key_bits": 1024, "not_after": "2026-02-15T00:00:00Z"}
    out = mod.generate_renewal_checklist(cert, as_of="2026-03-01T00:00:00Z", hostname="wrong.example.com")
    assert out["verdict"] == "block"
    priorities = [s["priority"] for s in out["checklist"]]
    assert "P0" in priorities and "P1" in priorities


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("verify_chain", {"chain": []})["ok"] is False
    assert mod.handle_tool("score_expiry_batch", {"certificates": []})["ok"] is False
    assert mod.handle_tool("audit_certificate", {"cert": _healthy_leaf(), "as_of": "not-a-date"})["ok"] is False

    out = mod.handle_tool("match_san_hostname", {"hostname": "app.example.com", "san_dns": ["*.example.com"]})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "match_san_hostname"

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "match_san_hostname", "--args", json.dumps({"hostname": "a.example.com", "san_dns": ["*.example.com"]})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["result"]["matched"] is True
    assert mod.main(["--tool", "match_san_hostname", "--args", "{bad"]) == 2
