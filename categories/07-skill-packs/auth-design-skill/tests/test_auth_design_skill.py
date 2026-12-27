"""Tests for auth-design-skill."""

from __future__ import annotations

import json
import pathlib

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_manifest_and_skill_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-auth-design-skill"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.strip().lower() for t in tags})
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---") and "name: auth-design-skill" in skill
    assert len(TOOL_SPEC) == 5


def test_audit_oidc_pkce() -> None:
    good = handle_tool("audit_oidc_pkce", {
        "grant_type": "authorization_code",
        "pkce_method": "S256",
        "validates_state": True,
        "validates_nonce": True,
        "exact_redirect_uri": True,
        "validates_iss_aud": True,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_oidc_pkce", {
        "grant_type": "implicit",
        "pkce_method": "plain",
        "exact_redirect_uri": False,
        "validates_iss_aud": False,
    })
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 3


def test_audit_mfa_passkeys() -> None:
    good = handle_tool("audit_mfa_passkeys", {
        "supports_webauthn": True,
        "recovery_codes_hashed": True,
        "recovery_codes_single_use": True,
        "step_up_for_sensitive_ops": True,
        "rate_limited_verification": True,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_mfa_passkeys", {
        "supports_webauthn": False,
        "recovery_codes_hashed": False,
        "recovery_codes_single_use": False,
        "rate_limited_verification": False,
        "sms_only_mfa": True,
    })
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"


def test_audit_session_csrf() -> None:
    good = handle_tool("audit_session_csrf", {
        "http_only": True,
        "secure_cookie": True,
        "same_site": "Lax",
        "csrf_protection": True,
        "rotates_on_login": True,
        "rotates_on_privilege_change": True,
        "revocation_supported": True,
        "idle_timeout_min": 30,
        "absolute_timeout_hours": 12,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_session_csrf", {
        "http_only": False,
        "secure_cookie": False,
        "same_site": "none",
        "csrf_protection": False,
        "rotates_on_login": False,
        "revocation_supported": False,
    })
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 5


def test_build_checklist_profiles() -> None:
    web = handle_tool("build_auth_checklist", {"profile": "web_spa"})
    b2b = handle_tool("build_auth_checklist", {"profile": "b2b_enterprise"})
    assert web["ok"] is True and web["result"]["total_items"] == 5
    assert b2b["ok"] is True and any("SCIM" in i["item"] for i in b2b["result"]["items"])


def test_render_auth_review() -> None:
    rep = handle_tool("render_auth_review", {
        "app_name": "portal",
        "oidc": {"grant_type": "authorization_code", "pkce_method": "S256", "validates_state": True, "validates_nonce": True, "exact_redirect_uri": True},
        "mfa": {"supports_webauthn": True, "recovery_codes_hashed": True, "recovery_codes_single_use": True, "step_up_for_sensitive_ops": True, "rate_limited_verification": True},
        "session": {"http_only": True, "secure_cookie": True, "same_site": "Strict", "csrf_protection": True, "rotates_on_login": True, "revocation_supported": True, "idle_timeout_min": 30, "absolute_timeout_hours": 12},
    })
    assert rep["ok"] is True and rep["result"]["gate_status"] == "READY"
    assert "Overall Gate: READY" in rep["result"]["markdown"]


def test_error_handling() -> None:
    assert handle_tool("missing", {})["ok"] is False
    assert handle_tool("audit_oidc_pkce", {})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "build_auth_checklist", "--args", json.dumps({"profile": "mobile"})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and any("keychain" in i["item"] for i in out["result"]["items"])
    assert main(["--tool", "build_auth_checklist", "--args", "{bad"]) == 2
