"""Tests for api-key-policy-chk plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import api_key_policy_chk as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-api-key-policy-chk"
    assert manifest["slug"] == "api-key-policy-chk"
    assert manifest["category"] == "安全与权限"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_check_key_naming() -> None:
    res = mod.check_key_naming(["pay_prod_", "app_test_", "badprefix", "svc_prod"])
    assert res["valid_count"] == 2
    assert res["invalid_count"] == 2


def test_audit_key_inventory_flags_risks() -> None:
    keys = [
        {
            "id": "k1",
            "status": "active",
            "prefix": "bad",
            "owner": "",
            "scopes": ["*"],
            "created_at": "2025-01-01T00:00:00Z",
            "expires_at": "2025-12-01T00:00:00Z",
            "last_used_at": "2025-10-01T00:00:00Z",
        },
        {
            "id": "k2",
            "status": "revoked",
            "scopes": ["*"],
        },
    ]
    res = mod.audit_key_inventory(keys, as_of="2026-03-01T00:00:00Z")
    assert res["active_keys"] == 1
    assert res["verdict"] == "block"
    ids = {f["rule_id"] for f in res["findings"]}
    assert {"KEY-NO-OWNER", "KEY-BAD-PREFIX", "KEY-OVERBROAD-SCOPE", "KEY-EXPIRED-ACTIVE", "KEY-ROTATION-OVERDUE", "KEY-STALE-UNUSED"} <= ids


def test_audit_healthy_key_passes() -> None:
    keys = [
        {
            "id": "k-ok",
            "status": "active",
            "prefix": "orders_prod_",
            "owner": "team-payments",
            "scopes": ["orders:read"],
            "created_at": "2026-02-01T00:00:00Z",
            "expires_at": "2026-05-01T00:00:00Z",
            "last_used_at": "2026-02-28T00:00:00Z",
        }
    ]
    res = mod.audit_key_inventory(keys, as_of="2026-03-01T00:00:00Z")
    assert res["verdict"] == "pass"
    assert res["compliance_score"] == 100


def test_plan_rotation_schedule() -> None:
    keys = [
        {"id": "old", "status": "active", "owner": "t1", "scopes": ["r"], "created_at": "2025-09-01T00:00:00Z", "expires_at": "2026-06-01T00:00:00Z"},
        {"id": "soon", "status": "active", "owner": "t2", "scopes": ["r"], "created_at": "2026-01-01T00:00:00Z", "expires_at": "2026-03-20T00:00:00Z"},
        {"id": "fresh", "status": "active", "owner": "t3", "scopes": ["r"], "created_at": "2026-02-15T00:00:00Z", "expires_at": "2026-06-15T00:00:00Z"},
    ]
    res = mod.plan_rotation_schedule(keys, as_of="2026-03-01T00:00:00Z", rotation_days=90)
    assert res["priority_counts"] == {"P0": 1, "P1": 1, "P2": 1}
    assert [s["id"] for s in res["schedule"]] == ["old", "soon", "fresh"]


def test_evaluate_key_policy() -> None:
    bad = mod.evaluate_key_policy({"max_ttl_days": 0, "rotation_days": 365, "stale_revoke_days": 200, "require_owner": False, "require_scoped": False})
    assert bad["verdict"] == "block"

    good = mod.evaluate_key_policy({"max_ttl_days": 90, "rotation_days": 90, "stale_revoke_days": 30, "require_owner": True, "require_scoped": True})
    assert good["verdict"] == "pass"


def test_diff_key_inventories() -> None:
    before = [{"id": "k1", "status": "active", "scopes": ["read"]}, {"id": "k2", "status": "active", "scopes": ["read"]}]
    after = [{"id": "k1", "status": "active", "scopes": ["read", "write"]}, {"id": "k3", "status": "active", "scopes": ["read"]}]
    out = mod.handle_tool("diff_key_inventories", {"before": before, "after": after})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["added"] == ["k3"]
    assert out["result"]["removed"] == ["k2"]
    assert out["result"]["scope_expanded"][0]["added_scopes"] == ["write"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("audit_key_inventory", {"keys": "bad"})["ok"] is False
    assert mod.handle_tool("audit_key_inventory", {"keys": [{"id": "x", "created_at": "bad-date"}]})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "check_key_naming", "--args", json.dumps({"prefixes": ["svc_prod_"]})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["valid_count"] == 1
    assert mod.main(["--tool", "check_key_naming", "--args", "{bad"]) == 2
