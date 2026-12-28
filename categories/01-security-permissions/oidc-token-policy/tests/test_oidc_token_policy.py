"""Tests for oidc-token-policy plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import oidc_token_policy as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-oidc-token-policy"
    assert manifest["slug"] == "oidc-token-policy"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_recommend_oidc_baselines_pass() -> None:
    for tier in ("standard", "high_security", "m2m"):
        res = mod.recommend_oidc_baseline(tier)
        assert res["tier"] == tier
        assert res["audit"]["verdict"] == "pass"
        assert res["audit"]["compliance_score"] == 100


def test_check_token_lifetimes_flags_excess() -> None:
    res = mod.check_token_lifetimes("public", access_ttl_seconds=7200, id_ttl_seconds=3600, refresh_ttl_seconds=9999999, auth_code_ttl_seconds=300)
    ids = {f["rule_id"] for f in res["findings"]}
    assert {"OIDC-ACCESS-TTL-HIGH", "OIDC-ID-TTL-HIGH", "OIDC-REFRESH-TTL-HIGH", "OIDC-AUTHCODE-TTL-HIGH"} <= ids

    m2m = mod.check_token_lifetimes("machine", access_ttl_seconds=900, refresh_ttl_seconds=600)
    assert any(f["rule_id"] == "OIDC-M2M-REFRESH" for f in m2m["findings"])


def test_audit_token_policy_weak_blocked() -> None:
    weak = {
        "client_type": "public",
        "access_ttl_seconds": 86400,
        "refresh_ttl_seconds": 9999999,
        "pkce_required": False,
        "refresh_rotation": False,
        "require_audience_binding": False,
        "signing_algs": ["none", "HS256"],
        "clock_skew_seconds": 900,
    }
    res = mod.audit_token_policy(weak)
    assert res["verdict"] == "block"
    ids = {f["rule_id"] for f in res["findings"]}
    assert {"OIDC-NO-PKCE", "OIDC-NO-REFRESH-ROTATION", "OIDC-NO-AUD-BINDING", "OIDC-ALG-NONE", "OIDC-EXCESSIVE-SKEW"} <= ids


def test_audit_revocation_setup() -> None:
    bad = mod.audit_revocation_setup({"revocation_enabled": False, "backchannel_logout": False, "jwks_cache_seconds": 200000, "refresh_rotation": True, "reuse_detection": False})
    ids = {f["rule_id"] for f in bad["findings"]}
    assert {"REV-DISABLED", "REV-NO-BACKCHANNEL-LOGOUT", "REV-JWKS-CACHE-LONG", "REV-NO-REUSE-DETECTION"} <= ids


def test_evaluate_id_token_claims() -> None:
    ok = mod.evaluate_id_token_claims(
        {"iss": "https://example.com", "sub": "u1", "aud": "client-1", "iat": 1000, "exp": 1900, "nonce": "n1"},
        expected_issuer="https://example.com",
        expected_client_id="client-1",
        expected_nonce="n1",
    )
    assert ok["verdict"] == "pass"

    bad = mod.evaluate_id_token_claims(
        {"iss": "https://other.test", "sub": "u1", "aud": ["c1", "c2"], "iat": 1000, "exp": 9000, "nonce": "bad"},
        expected_issuer="https://example.com",
        expected_client_id="c1",
        expected_nonce="n1",
    )
    assert bad["verdict"] == "block"
    ids = {f["rule_id"] for f in bad["findings"]}
    assert {"ID-ISS-MISMATCH", "ID-AZP-MISMATCH", "ID-NONCE-MISMATCH", "ID-LONG-TTL"} <= ids


def test_handle_tool_envelope() -> None:
    out = mod.handle_tool("recommend_oidc_baseline", {"tier": "high_security"})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "recommend_oidc_baseline"


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("recommend_oidc_baseline", {"tier": "bad"})["ok"] is False
    assert mod.handle_tool("check_token_lifetimes", {"client_type": "bad", "access_ttl_seconds": 10})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "recommend_oidc_baseline", "--args", json.dumps({"tier": "m2m"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["audit"]["verdict"] == "pass"
    assert mod.main(["--tool", "audit_token_policy", "--args", "{bad"]) == 2
