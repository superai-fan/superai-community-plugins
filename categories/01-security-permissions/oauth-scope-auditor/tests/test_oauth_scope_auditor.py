"""Tests for oauth-scope-auditor plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import oauth_scope_auditor as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-oauth-scope-auditor"
    assert manifest["slug"] == "oauth-scope-auditor"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_audit_client_config_secure_passes() -> None:
    cfg = {
        "client_id": "spa-web",
        "client_type": "public",
        "grant_types": ["authorization_code", "refresh_token"],
        "pkce_required": True,
        "pkce_method": "S256",
        "refresh_token_rotation": True,
        "access_token_ttl_seconds": 900,
        "refresh_token_ttl_seconds": 604800,
        "redirect_uris": ["https://app.example.com/callback"],
        "scopes": ["openid", "profile", "docs:read"],
    }
    res = mod.audit_client_config(cfg)
    assert res["verdict"] == "pass"
    assert res["security_score"] == 100


def test_audit_client_config_flags_legacy_grants_pkce_and_redirects() -> None:
    cfg = {
        "client_id": "legacy-cli",
        "client_type": "public",
        "grant_types": ["implicit", "password", "authorization_code", "refresh_token"],
        "pkce_required": False,
        "refresh_token_rotation": False,
        "access_token_ttl_seconds": 86400,
        "redirect_uris": ["https://*.example.com/cb", "http://app.example.com/cb"],
        "scopes": ["admin:*", "offline_access"],
    }
    res = mod.audit_client_config(cfg)
    assert res["verdict"] == "block"
    ids = {f["rule_id"] for f in res["findings"]}
    assert {
        "OAUTH-DEPRECATED-IMPLICIT", "OAUTH-DEPRECATED-PASSWORD", "OAUTH-PKCE-MISSING",
        "OAUTH-WILDCARD-REDIRECT", "OAUTH-INSECURE-REDIRECT", "OAUTH-LONG-ACCESS-TTL",
        "OAUTH-NO-REFRESH-ROTATION", "SCOPE-WILDCARD-ADMIN",
    } <= ids


def test_audit_scope_grants_classification() -> None:
    res = mod.audit_scope_grants(["openid", "repo:write", "repo:delete", "users:admin", "offline_access"])
    assert res["scope_count"] == 5
    assert res["tier_counts"]["admin"] == 1
    assert res["tier_counts"]["destructive"] == 1
    assert res["verdict"] == "block"


def test_detect_scope_conflicts_sod() -> None:
    res = mod.detect_scope_conflicts(["orders:write", "orders:approve", "billing:read", "roles:write"])
    ids = {c["id"] for c in res["conflicts"]}
    assert "SOD-WRITE-APPROVE" in ids
    assert "RISK-BILLING-USER-MGMT" in ids


def test_recommend_minimal_scopes() -> None:
    res = mod.recommend_minimal_scopes(
        granted_scopes=["openid", "repo:*", "admin:users", "billing:read"],
        required_scopes=["openid", "repo:read"],
    )
    assert res["recommended_scopes"] == ["openid", "repo:read"]
    assert "admin:users" in res["excess_scopes"]
    assert res["missing_scopes"] == []
    assert res["risk_reduction"] > 0


def test_compare_scope_revisions() -> None:
    expanded = mod.compare_scope_revisions(["openid", "docs:read"], ["openid", "docs:read", "docs:delete"])
    assert expanded["privilege_expanded"] is True
    assert expanded["added"] == ["docs:delete"]
    assert expanded["risk_delta"] > 0

    tightened = mod.compare_scope_revisions(["openid", "admin:*"], ["openid", "docs:read"])
    assert tightened["privilege_expanded"] is False
    assert tightened["risk_delta"] < 0


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("audit_client_config", {"config": "bad"})["ok"] is False
    assert mod.handle_tool("audit_scope_grants", {"scopes": "bad"})["ok"] is False

    out = mod.handle_tool("detect_scope_conflicts", {"scopes": ["openid", "profile"]})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "detect_scope_conflicts"

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "audit_scope_grants", "--args", json.dumps({"scopes": ["openid"]})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["verdict"] == "pass"
    assert mod.main(["--tool", "audit_scope_grants", "--args", "{bad"]) == 2
