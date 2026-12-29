"""Tests for plugin-usage-meter plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import plugin_usage_meter as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-plugin-usage-meter"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_rollup_usage_events() -> None:
    events = [
        {"tenant": "acme", "plugin_id": "p1", "calls": 100, "bytes_io": 500_000, "compute_ms": 2000, "p95_ms": 120},
        {"tenant": "acme", "plugin_id": "p2", "calls": 50, "bytes_io": 500_000, "compute_ms": 1000, "p95_ms": 250},
    ]
    res = mod.rollup_usage_events(events)
    assert res["tenant_count"] == 1
    assert res["plugin_count"] == 2
    assert res["by_tenant"]["acme"]["calls"] == 150
    assert res["by_tenant"]["acme"]["bytes_mb"] == 1.0
    assert res["by_tenant"]["acme"]["max_p95_ms"] == 250.0


def test_evaluate_tier_overages() -> None:
    ok = mod.evaluate_tier_overages("starter", calls=5000)
    assert ok["has_overage"] is False

    over = mod.evaluate_tier_overages("starter", calls=15000, compute_units=1500, bytes_mb=350)
    assert over["has_overage"] is True
    assert over["overage"]["calls"] == 5000
    assert over["overage"]["compute_units"] == 500.0


def test_calculate_invoice_lines_exact_decimal() -> None:
    inv = mod.calculate_invoice_lines("acme", "starter", calls=20000, compute_units=1500, bytes_mb=350, tax_rate=0.1)
    # 0 + (10 * 0.50 = 5.00) + (5 * 0.20 = 1.00) + (1 * 0.10 = 0.10) = 6.10; tax 0.61; total 6.71
    assert inv["subtotal"] == "6.10"
    assert inv["tax"] == "0.61"
    assert inv["total"] == "6.71"


def test_forecast_monthly_bill() -> None:
    fc = mod.forecast_monthly_bill("acme", "growth", elapsed_days=10, cycle_days=30, calls=50000, budget=60.0)
    assert fc["projected_calls"] == 150000
    assert fc["over_budget"] is True


def test_render_usage_invoice_md() -> None:
    md = mod.render_usage_invoice_md("acme", "growth", calls=120000)
    assert "# Usage Invoice: acme (growth)" in md["markdown"]
    assert "$59.00" in md["markdown"]


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("evaluate_tier_overages", {"tier": "starter", "calls": 100})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "evaluate_tier_overages"

    assert mod.handle_tool("evaluate_tier_overages", {"tier": "vip", "calls": 10})["ok"] is False
    assert mod.handle_tool("forecast_monthly_bill", {"tenant": "a", "tier": "starter", "elapsed_days": 0, "calls": 10})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "calculate_invoice_lines", "--args", json.dumps({"tenant": "acme", "tier": "starter", "calls": 12000})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["total"] == "1.00"

    assert mod.main(["--tool", "calculate_invoice_lines", "--args", "{bad"]) == 2
