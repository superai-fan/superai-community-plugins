"""Tests for channel-cost-calc plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import channel_cost_calc as mod


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-channel-cost-calc"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])


def test_calculate_channel_costs_exact() -> None:
    # push: 1000 * 0.0002 = 0.20, remaining 280
    # email: 280 * 0.0010 = 0.28, remaining 28
    # sms: 28 * 0.0450 = 1.26, remaining 1.12
    res = mod.calculate_channel_costs(1000, ["push", "email", "sms"])
    assert res["total_cost"] == 1.74
    assert res["effective_delivery_pct"] == 99.89
    assert res["steps"][0]["delivered"] == 720.0


def test_optimize_fallback_waterfall() -> None:
    opt = mod.optimize_fallback_waterfall(10000, min_delivery_rate=0.98, max_hops=3)
    assert opt["meets_sla"] is True
    assert opt["recommended"]["effective_delivery_pct"] >= 98.0
    assert opt["recommended"]["waterfall"][0] == "push"


def test_compare_channel_mixes() -> None:
    comp = mod.compare_channel_mixes(
        10000,
        {
            "sms_only": ["sms"],
            "push_email_sms": ["push", "email", "sms"],
            "email_im": ["email", "im"],
        },
    )
    assert comp["comparison"][0]["mix_name"] == "email_im"
    assert comp["comparison"][-1]["mix_name"] == "sms_only"
    assert comp["comparison"][-1]["delta_from_cheapest"] > 0


def test_simulate_volume_budget_discounts() -> None:
    proj = mod.simulate_volume_budget(
        [1000, 100000],
        ["push", "email", "sms"],
        discount_tiers=[{"min_volume": 50000, "discount_pct": 10}],
    )
    assert proj["projections"][0]["discount_pct"] == 0.0
    assert proj["projections"][1]["discount_pct"] == 10.0
    assert proj["projections"][1]["net_cost"] < proj["projections"][1]["gross_cost"]


def test_render_cost_report_markdown() -> None:
    md = mod.render_cost_report_markdown(1000, ["push", "email", "sms"], title="Fallback Spend")
    assert "# Fallback Spend" in md["content"]
    assert "push -> email -> sms" in md["content"]
    assert "$1.74" in md["content"]


def test_validation_errors() -> None:
    assert mod.handle_tool("calculate_channel_costs", {"volume": 0, "waterfall": ["email"]})["ok"] is False
    assert mod.handle_tool("calculate_channel_costs", {"volume": 100, "waterfall": ["fax"]})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "calculate_channel_costs", "--args", json.dumps({"volume": 1000, "waterfall": ["push", "email", "sms"]})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["total_cost"] == 1.74
