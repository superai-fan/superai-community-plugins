"""Tests for scim-user-diff plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import scim_user_diff as mod


def _user(username: str, active: bool = True, title: str = "Eng", dept: str = "Core") -> dict:
    return {
        "schemas": [mod.SCIM_USER_SCHEMA, mod.SCIM_ENTERPRISE_SCHEMA],
        "userName": username,
        "displayName": username.split("@")[0].title(),
        "active": active,
        "title": title,
        "emails": [{"value": username, "type": "work", "primary": True}],
        mod.SCIM_ENTERPRISE_SCHEMA: {"department": dept},
    }


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-scim-user-diff"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_validate_scim_user_valid_and_invalid() -> None:
    assert mod.validate_scim_user(_user("alice@example.com"))["valid"] is True
    bad = {"schemas": [], "active": "yes", "emails": [{"value": "bad", "primary": True}, {"value": "b@example.com", "primary": True}]}
    res = mod.validate_scim_user(bad)
    assert res["valid"] is False
    codes = {i["code"] for i in res["issues"]}
    assert "MISSING_USERNAME" in codes
    assert "INVALID_ACTIVE" in codes
    assert "MULTIPLE_PRIMARY_EMAILS" in codes


def test_validate_scim_group_duplicate_member() -> None:
    grp = {
        "schemas": [mod.SCIM_GROUP_SCHEMA],
        "displayName": "Engineering",
        "members": [{"value": "u1"}, {"value": "u1"}, {"value": "u2"}],
    }
    res = mod.validate_scim_group(grp)
    assert res["valid"] is True
    assert res["member_count"] == 2
    assert any(i["code"] == "DUPLICATE_MEMBER" for i in res["issues"])


def test_compute_user_sync_diff_and_circuit_breaker() -> None:
    src = [_user("alice@example.com", active=False), _user("carol@example.com", active=True)]
    tgt = [_user("alice@example.com", active=True), _user("bob@example.com", active=True)]
    diff = mod.compute_user_sync_diff(src, tgt, max_delete_pct=20.0)
    assert diff["counts"]["create"] == 1
    assert diff["counts"]["suspend"] == 1
    assert diff["counts"]["deprovision"] == 1
    assert diff["delete_pct"] == 50.0
    assert diff["circuit_breaker_triggered"] is True
    assert diff["safe_to_apply"] is False


def test_build_scim_patch_ops_enterprise_ext() -> None:
    old_u = _user("alice@example.com", title="Eng", dept="Core")
    new_u = _user("alice@example.com", title="Staff Eng", dept="Platform")
    patch = mod.build_scim_patch_ops(old_u, new_u)
    assert patch["schemas"] == [mod.SCIM_PATCH_SCHEMA]
    paths = {op["path"] for op in patch["Operations"]}
    assert "title" in paths
    assert f"{mod.SCIM_ENTERPRISE_SCHEMA}:department" in paths


def test_diff_group_memberships() -> None:
    src_g = {"displayName": "Ops", "members": [{"value": "u1"}, {"value": "u3"}]}
    tgt_g = {"displayName": "Ops", "members": [{"value": "u1"}, {"value": "u2"}]}
    diff = mod.diff_group_memberships(src_g, tgt_g)
    assert diff["added_ids"] == ["u3"]
    assert diff["removed_ids"] == ["u2"]
    assert len(diff["patch"]["Operations"]) == 2


def test_sync_diff_reactivate_and_safe_apply() -> None:
    src = [_user("a@example.com", True), _user("b@example.com", True)]
    tgt = [_user("a@example.com", False), _user("b@example.com", True)]
    diff = mod.compute_user_sync_diff(src, tgt, max_delete_pct=20.0)
    assert diff["counts"]["reactivate"] == 1
    assert diff["safe_to_apply"] is True


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_user_sync_diff", {"source_users": [], "target_users": [], "max_delete_pct": 150})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"user": _user("cli@example.com")})
    assert mod.main(["--tool", "validate_scim_user", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["valid"] is True
