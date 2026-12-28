"""Tests for plugin-price-calc."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
if str(PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main  # noqa: E402

SAMPLE_ITEMS = [
    {"name": "core-plugin", "price": 40.0, "unit_cost": 8.0},
    {"name": "audit-addon", "price": 60.0, "unit_cost": 12.0},
]


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id",
        "slug",
        "name_en",
        "name_zh",
        "version",
        "category",
        "execution_mode",
        "compat",
        "license",
        "intent_tags",
        "summary_en",
        "summary_zh",
        "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-plugin-price-calc"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_simulate_revenue_share() -> None:
    res = handle_tool(
        "simulate_revenue_share",
        {"gross_revenue": 10000.0, "platform_fee_pct": 15.0, "payment_fee_pct": 2.9, "fixed_fee_per_tx": 0.3, "tx_count": 100, "refund_rate_pct": 2.0},
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["net_sales"] == 9800.0
    assert data["creator_payout"] > 7900.0
    assert data["effective_take_rate_pct"] > 17.9


def test_price_bundle_tiers() -> None:
    res = handle_tool("price_bundle_tiers", {"items": SAMPLE_ITEMS, "bundle_discount_pct": 20.0})
    assert res["ok"] is True
    data = res["result"]
    assert data["standalone_total"] == 100.0
    assert data["bundle_price"] == 80.0
    assert data["bundle_margin_pct"] == 75.0
    assert data["breakeven_conversion_lift_pct"] == 33.33


def test_project_creator_payouts() -> None:
    res = handle_tool(
        "project_creator_payouts",
        {
            "tiers": [
                {"name": "pro", "subscribers": 100, "monthly_price": 20.0, "usage_revenue": 500.0, "annual_share_pct": 50.0},
                {"name": "team", "subscribers": 20, "monthly_price": 80.0, "usage_revenue": 400.0, "annual_share_pct": 0.0},
            ],
            "platform_fee_pct": 10.0,
            "annual_discount_pct": 20.0,
        },
    )
    assert res["ok"] is True
    summary = res["result"]["summary"]
    assert summary["total_mrr"] == 4300.0
    assert summary["total_creator_payout_monthly"] == 3870.0


def test_optimize_bundle_discount() -> None:
    res = handle_tool(
        "optimize_bundle_discount",
        {"items": SAMPLE_ITEMS, "min_margin_pct": 60.0, "max_discount_pct": 60.0, "step_pct": 10.0},
    )
    assert res["ok"] is True
    assert res["result"]["recommended"]["discount_pct"] == 50.0
    assert res["result"]["recommended"]["bundle_margin_pct"] == 60.0


def test_render_pricing_report() -> None:
    res = handle_tool(
        "render_pricing_report",
        {"items": SAMPLE_ITEMS, "bundle_discount_pct": 20.0, "title": "Wave 21 Pricing"},
    )
    assert res["ok"] is True
    assert "# Wave 21 Pricing" in res["result"]["markdown"]
    assert "Break-even conversion lift" in res["result"]["markdown"]


def test_errors() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("simulate_revenue_share", {"gross_revenue": -5})["ok"] is False
    assert handle_tool("price_bundle_tiers", {"items": [], "bundle_discount_pct": 10})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5
    assert main(["--tool", "simulate_revenue_share", "--args", "{bad"]) == 2
    assert json.loads(capsys.readouterr().out)["ok"] is False
    assert main(["--tool", "simulate_revenue_share", "--args", json.dumps({"gross_revenue": 1000})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["creator_payout"] > 0
