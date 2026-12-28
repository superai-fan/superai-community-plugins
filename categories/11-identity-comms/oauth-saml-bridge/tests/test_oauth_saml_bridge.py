"""Tests for oauth-saml-bridge plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import oauth_saml_bridge as mod


def _sample_attrs() -> dict:
    return {
        "NameID": "u-1001",
        "urn:oid:0.9.2342.19200300.100.1.3": "alice@example.com",
        "urn:oid:2.5." + "4.42": "Alice",
        "memberOf": ["eng-admins", "staff"],
        "custom_cost_center": "CC-42",
    }


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-oauth-saml-bridge"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])


def test_map_saml_to_oidc() -> None:
    res = mod.map_saml_to_oidc(_sample_attrs(), custom_map={"custom_cost_center": "cost_center"})
    assert res["oidc_claims"]["sub"] == "u-1001"
    assert res["oidc_claims"]["email"] == "alice@example.com"
    assert res["oidc_claims"]["cost_center"] == "CC-42"
    assert res["unmapped_count"] == 0
    assert "groups" in res["required_scopes"]


def test_verify_role_parity() -> None:
    personas = [{"name": "alice", "attributes": _sample_attrs()}]
    rules = {"admin": ["eng-admins"], "viewer": ["staff"]}
    ok = mod.verify_role_parity(personas, rules)
    assert ok["all_parity_ok"] is True
    assert ok["results"][0]["oidc_roles"] == ["admin", "viewer"]


def test_audit_unmapped_attributes_and_gaps() -> None:
    audit = mod.audit_unmapped_attributes([_sample_attrs()], configured_scopes=["openid", "email"])
    assert audit["migration_ready"] is False
    assert audit["unmapped_attributes"] == ["custom_cost_center"]
    assert "groups" in audit["scope_gaps"]


def test_generate_migration_checklist() -> None:
    cl = mod.generate_migration_checklist([_sample_attrs()], configured_scopes=["openid", "email"])
    assert cl["step_count"] == 5
    assert cl["steps"][0]["done"] is True
    assert cl["steps"][1]["done"] is False


def test_render_migration_markdown() -> None:
    md = mod.render_migration_markdown(_sample_attrs(), title="SSO Migration")
    assert "# SSO Migration" in md["content"]
    assert "UNMAPPED" in md["content"]


def test_validation_errors() -> None:
    assert mod.handle_tool("audit_unmapped_attributes", {"sample_assertions": []})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "map_saml_to_oidc", "--args", json.dumps({"attributes": _sample_attrs()})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["mapped_count"] == 4
