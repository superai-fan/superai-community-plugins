"""Tests for plugin-rate-tier plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import plugin_rate_tier as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-plugin-rate-tier"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_evaluate_entitlement() -> None:
    assert mod.evaluate_entitlement("pro", "audit_logs")["allowed"] is True
    denied = mod.evaluate_entitlement("free", "sso_saml")
    assert denied["allowed"] is False
    assert denied["suggested_tier"] == "enterprise"

    gf = mod.evaluate_entitlement("free", "audit_logs", grandfathered_features=["audit_logs"])
    assert gf["allowed"] is True
    assert gf["source"] == "grandfathered"


def test_validate_tier_matrix() -> None:
    assert mod.validate_tier_matrix(mod.DEFAULT_MATRIX)["valid"] is True
    broken = {
        "free": {"features": ["a", "b"], "quotas": {"rpm": 100}},
        "pro": {"features": ["a"], "quotas": {"rpm": 50}},
    }
    res = mod.validate_tier_matrix(broken, tier_order=["free", "pro"])
    assert res["valid"] is False
    assert res["violation_count"] == 2


def test_compute_seat_overage_exact() -> None:
    res = mod.compute_seat_overage("pro", active_seats=15, proration_factor=0.5)
    # base 39 + overage (5 * 12 = 60) = 99; * 0.5 = 19.50 + 30.00 = 49.50
    assert res["overage_seats"] == 5
    assert res["base_charge"] == "19.50"
    assert res["overage_charge"] == "30.00"
    assert res["total_charge"] == "49.50"


def test_plan_tier_upgrade() -> None:
    up = mod.plan_tier_upgrade("free", "pro")
    assert up["is_upgrade"] is True
    assert "audit_logs" in up["unlocked_features"]
    assert up["monthly_price_delta"] == "39.00"


def test_audit_grandfathered_tenants() -> None:
    tenants = [
        {"tenant": "old", "feature": "audit_logs", "expires_at": "2026-12-01"},
        {"tenant": "soon", "feature": "cloud_mcp", "expires_at": "2027-01-10"},
        {"tenant": "ok", "feature": "sso_saml", "expires_at": "2027-06-01"},
    ]
    res = mod.audit_grandfathered_tenants(tenants, as_of_date="2026-12-26", warn_days=30)
    assert res["summary"] == {"expired": 1, "expiring_soon": 1, "active": 1}


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("plan_tier_upgrade", {"current_tier": "free", "target_tier": "enterprise"})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "plan_tier_upgrade"

    assert mod.handle_tool("evaluate_entitlement", {"tier": "vip", "feature": "x"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "evaluate_entitlement", "--args", json.dumps({"tier": "pro", "feature": "audit_logs"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["allowed"] is True

    assert mod.main(["--tool", "evaluate_entitlement", "--args", "{bad"]) == 2
