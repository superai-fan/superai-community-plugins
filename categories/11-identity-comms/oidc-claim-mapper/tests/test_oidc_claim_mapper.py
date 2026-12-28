"""Tests for oidc-claim-mapper plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import oidc_claim_mapper as mod

NOW = 1735200000


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-oidc-claim-mapper"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_validate_discovery_doc_clean_and_insecure() -> None:
    good = {
        "issuer": "https://idp.example.test",
        "authorization_endpoint": "https://idp.example.test/auth",
        "jwks_uri": "https://idp.example.test/jwks",
        "response_types_supported": ["code"],
        "subject_types_supported": ["public"],
        "id_token_signing_alg_values_supported": ["RS256", "ES256"],
        "code_challenge_methods_supported": ["S256"],
    }
    assert mod.validate_discovery_doc(good)["verdict"] == "pass"

    bad = dict(good)
    bad["authorization_endpoint"] = "http://idp.example.test/auth"
    bad["id_token_signing_alg_values_supported"] = ["none"]
    bad["code_challenge_methods_supported"] = ["plain"]
    res = mod.validate_discovery_doc(bad)
    assert res["valid"] is False
    codes = {i["code"] for i in res["issues"]}
    assert "INSECURE_SCHEME" in codes
    assert "INSECURE_ALG_NONE" in codes
    assert "MISSING_PKCE_S256" in codes


def test_validate_claims_window_and_audience() -> None:
    claims = {
        "iss": "https://idp.example.test",
        "sub": "user-42",
        "aud": ["app-web", "app-cli"],
        "email": "alice@example.com",
        "email_verified": True,
        "iat": NOW - 60,
        "nbf": NOW - 60,
        "exp": NOW + 300,
    }
    ok_res = mod.validate_claims(claims, "https://idp.example.test", "app-web", now_ts=NOW)
    assert ok_res["valid"] is True

    expired = mod.validate_claims(claims, "https://idp.example.test", "app-web", now_ts=NOW + 400)
    assert expired["valid"] is False
    assert any(i["code"] == "CLAIMS_EXPIRED" for i in expired["issues"])

    bad_aud = mod.validate_claims(claims, "https://idp.example.test", "other-app", now_ts=NOW)
    assert bad_aud["valid"] is False
    assert any(i["code"] == "AUDIENCE_MISMATCH" for i in bad_aud["issues"])


def test_normalize_identity_profile_providers() -> None:
    ws = mod.normalize_identity_profile(
        {"sub": "u1", "email": "Alice@Example.com", "email_verified": True, "name": "Alice", "hd": "example.com", "groups": ["eng", "ops"]},
        provider="workspace",
    )
    assert ws["profile"]["email"] == "alice@example.com"
    assert ws["profile"]["tenant_id"] == "example.com"
    assert ws["profile"]["groups"] == ["eng", "ops"]

    saml = mod.normalize_identity_profile(
        {"NameID": "s-99", "mail": "bob@example.test", "displayName": "Bob", "tenant": "t-acme", "memberOf": "sec,platform"},
        provider="saml",
    )
    assert saml["profile"]["user_id"] == "s-99"
    assert saml["profile"]["groups"] == ["platform", "sec"]


def test_map_groups_to_roles_allowlist_and_deny_rule() -> None:
    profile = {
        "user_id": "u1",
        "email": "alice@example.com",
        "email_domain": "example.com",
        "tenant_id": "t-1",
        "groups": ["eng", "admins"],
        "attributes": {"dept": "core"},
    }
    rules = [
        {"id": "r1", "match_group": "eng", "role": "developer"},
        {"id": "r2", "match_group": "admins", "role": "org_admin"},
    ]
    res = mod.map_groups_to_roles(profile, rules, tenant_allowlist=["t-1"], domain_allowlist=["example.com"])
    assert res["allowed"] is True
    assert res["roles"] == ["developer", "org_admin"]

    blocked_tenant = mod.map_groups_to_roles(profile, rules, tenant_allowlist=["t-other"])
    assert blocked_tenant["allowed"] is False

    denied = mod.map_groups_to_roles(profile, [{"id": "d1", "match_group": "admins", "deny": True}])
    assert denied["allowed"] is False
    assert denied["denied_by"] == "d1"


def test_simulate_sso_onboarding_end_to_end() -> None:
    claims = {
        "iss": "https://idp.example.test",
        "sub": "u-7",
        "aud": "superai-app",
        "email": "carol@example.com",
        "email_verified": True,
        "hd": "example.com",
        "groups": ["ops"],
        "exp": NOW + 600,
    }
    cfg = {
        "provider": "workspace",
        "expected_issuer": "https://idp.example.test",
        "expected_audience": "superai-app",
        "now_ts": NOW,
        "domain_allowlist": ["example.com"],
        "role_rules": [{"id": "ops_role", "match_group": "ops", "role": "sre"}],
    }
    out = mod.simulate_sso_onboarding(claims, cfg)
    assert out["decision"] == "allow"
    assert out["role_mapping"]["roles"] == ["sre"]


def test_unverified_email_blocked_in_onboarding() -> None:
    claims = {"iss": "https://idp.example.test", "sub": "u-8", "email": "x@example.com", "email_verified": False, "exp": NOW + 60}
    out = mod.simulate_sso_onboarding(claims, {"expected_issuer": "https://idp.example.test", "now_ts": NOW})
    assert out["decision"] == "deny"
    assert out["stage_failed"] == "validate_claims"


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("normalize_identity_profile", {"claims": {}, "provider": "invalid"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"provider": "generic", "claims": {"sub": "u1", "email": "dev@example.com", "groups": ["dev"]}})
    assert mod.main(["--tool", "normalize_identity_profile", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["profile"]["user_id"] == "u1"
