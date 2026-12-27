"""Tests for group-sync-audit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import group_sync_audit as mod


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-group-sync-audit"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_detect_nested_cycles() -> None:
    groups = [
        {"id": "g1", "child_groups": ["g2"]},
        {"id": "g2", "child_groups": ["g1"]},
        {"id": "g3", "child_groups": []},
    ]
    res = mod.detect_nested_cycles(groups)
    assert res["has_cycles"] is True
    assert res["cycle_count"] >= 1


def test_resolve_effective_members_with_cycle_guard() -> None:
    groups = [
        {"id": "eng", "members": ["u1"], "child_groups": ["backend"]},
        {"id": "backend", "members": ["u2", "u3"], "child_groups": ["eng"]},
    ]
    res = mod.resolve_effective_members("eng", groups)
    assert res["direct_count"] == 1
    assert res["effective_count"] == 3
    assert res["effective_members"] == ["u1", "u2", "u3"]


def test_find_stale_guests() -> None:
    users = [
        {"id": "g1", "is_guest": True, "last_login": "2026-08-01T00:00:00Z"},
        {"id": "g2", "type": "guest", "last_login": "2026-12-20T00:00:00Z"},
        {"id": "g3", "is_guest": True},
        {"id": "e1", "is_guest": False, "last_login": "2025-01-01T00:00:00Z"},
    ]
    res = mod.find_stale_guests(users, stale_days=90, now_iso="2026-12-26T00:00:00Z")
    assert res["guest_count"] == 3
    assert res["stale_guest_count"] == 2


def test_audit_group_hygiene_flags_all_issues() -> None:
    groups = [
        {"id": "orphan", "owners": [], "members": ["u1", "ghost"]},
        {"id": "empty", "owners": ["u1"], "members": []},
        {"id": "big", "owners": ["u1"], "members": ["u1", "u2", "u3"]},
    ]
    users = [{"id": "u1"}, {"id": "u2"}, {"id": "u3"}, {"id": "g1", "is_guest": True}]
    audit = mod.audit_group_hygiene(groups, users=users, max_group_size=2, now_iso="2026-12-26T00:00:00Z")
    assert audit["clean"] is False
    assert audit["orphan_groups"] == ["orphan"]
    assert audit["empty_groups"] == ["empty"]
    assert audit["oversized_groups"][0]["id"] == "big"
    assert any(r.get("missing_user") == "ghost" for r in audit["dangling_refs"])


def test_compute_group_sync_diff_and_breaker() -> None:
    src = [{"id": "g1", "members": ["u1"]}, {"id": "g_new", "members": ["u9"]}]
    tgt = [{"id": "g1", "members": ["u1", "u2", "u3"]}, {"id": "g_old", "members": ["u8"]}]
    diff = mod.compute_group_sync_diff(src, tgt, max_remove_pct=25.0)
    assert diff["create_groups"] == ["g_new"]
    assert diff["delete_groups"] == ["g_old"]
    assert diff["circuit_breaker_triggered"] is True


def test_clean_group_audit_passes() -> None:
    groups = [{"id": "core", "owners": ["u1"], "members": ["u1", "u2"]}]
    users = [{"id": "u1"}, {"id": "u2"}]
    assert mod.audit_group_hygiene(groups, users=users)["clean"] is True


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("resolve_effective_members", {"group_id": "missing", "groups": []})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"groups": [{"id": "g1", "child_groups": ["g2"]}, {"id": "g2", "child_groups": ["g1"]}]})
    assert mod.main(["--tool", "detect_nested_cycles", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["has_cycles"] is True
