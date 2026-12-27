"""Tests for crypto-policy-lint plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import crypto_policy_lint as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-crypto-policy-lint"
    assert manifest["slug"] == "crypto-policy-lint"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_audit_tls_ciphers_modern_passes() -> None:
    res = mod.audit_tls_ciphers(
        ["TLS_AES_256_GCM_SHA384", "TLS_CHACHA20_POLY1305_SHA256", "TLS_ECDHE_RSA_WITH_AES_128_GCM_SHA256"],
        min_version="TLSv1.3",
    )
    assert res["verdict"] == "pass"
    assert res["grade"] == "A+"


def test_audit_tls_ciphers_flags_legacy_suites() -> None:
    res = mod.audit_tls_ciphers(
        ["TLS_RSA_WITH_RC4_128_MD5", "TLS_RSA_WITH_3DES_EDE_CBC_SHA"],
        min_version="TLSv1.0",
    )
    assert res["verdict"] == "block"
    ids = {f["rule_id"] for f in res["findings"]}
    assert {"TLS-DEPRECATED-VERSION", "TLS-RC4", "TLS-MD5", "TLS-3DES-DES", "TLS-NO-PFS"} <= ids


def test_audit_hash_and_kdf_weak_and_strong() -> None:
    weak = mod.audit_hash_and_kdf(
        hashes=["MD5", "SHA-1"],
        ciphers=["AES-128-ECB", "AES-256-CBC"],
        kdf={"algorithm": "pbkdf2", "iterations": 10000, "hash": "sha1", "static_salt": True},
    )
    assert weak["verdict"] == "block"
    ids = {f["rule_id"] for f in weak["findings"]}
    assert {"HASH-DEPRECATED", "CIPHER-ECB", "CIPHER-UNAUTH-CBC", "KDF-STATIC-OR-NO-SALT", "KDF-WEAK-HASH", "KDF-WEAK-ITERATIONS"} <= ids

    strong = mod.audit_hash_and_kdf(
        hashes=["SHA-256"],
        ciphers=["AES-256-GCM"],
        kdf={"algorithm": "argon2id", "memory_kib": 65536, "time_cost": 3},
    )
    assert strong["verdict"] == "pass"
    assert strong["compliance_score"] == 100


def test_audit_key_policy() -> None:
    res = mod.audit_key_policy([
        {"name": "legacy-rsa", "algorithm": "RSA", "bits": 1024},
        {"name": "old-des", "algorithm": "DES", "bits": 56},
        {"name": "aes-sign", "algorithm": "AES", "bits": 256, "purpose": "signing", "rotation_days": 900},
        {"name": "modern-ed", "algorithm": "ED25519", "bits": 256, "purpose": "signing"},
    ])
    assert res["verdict"] == "block"
    ids = {f["rule_id"] for f in res["findings"]}
    assert {"KEY-TOO-SHORT", "KEY-DEPRECATED-ALG", "KEY-MISUSED-PURPOSE", "KEY-STALE-ROTATION"} <= ids


def test_evaluate_crypto_profile() -> None:
    profile = {
        "tls": {"min_version": "TLSv1.3", "ciphers": ["TLS_AES_256_GCM_SHA384"]},
        "hashes": ["SHA-256"],
        "ciphers": ["AES-256-GCM"],
        "kdf": {"algorithm": "pbkdf2", "iterations": 600000, "hash": "sha256"},
        "keys": [{"name": "api", "algorithm": "ECDSA", "bits": 256}],
    }
    out = mod.handle_tool("evaluate_crypto_profile", {"profile": profile})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["verdict"] == "pass"
    assert out["result"]["grade"] == "A+"
    assert set(out["result"]["sections"].keys()) == {"tls", "hash_and_kdf", "keys"}


def test_suggest_upgrades() -> None:
    res = mod.suggest_upgrades(["MD5", "DES", "RSA-1024", "SHA-256"])
    assert len(res["upgrades"]) == 3
    assert res["unflagged"] == ["SHA-256"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("audit_tls_ciphers", {"ciphers": "bad"})["ok"] is False
    assert mod.handle_tool("audit_key_policy", {"keys": "bad"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "suggest_upgrades", "--args", json.dumps({"algorithms": ["RC4"]})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["upgrades"][0]["algorithm"] == "RC4"
    assert mod.main(["--tool", "suggest_upgrades", "--args", "{bad"]) == 2
