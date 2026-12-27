"""Tests for catalog-usage-sim."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
if str(PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main  # noqa: E402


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
    assert manifest["id"] == PLUGIN_ID == "superai-catalog-usage-sim"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_simulate_discovery_funnel() -> None:
    res = handle_tool(
        "simulate_discovery_funnel",
        {"impressions": 10000, "ctr_pct": 5.0, "install_pct": 20.0, "d30_pct": 40.0},
    )
    assert res["ok"] is True
    assert res["result"]["stages"]["clicks"] == 500
    assert res["result"]["stages"]["installs"] == 100
    assert res["result"]["stages"]["d30_retained"] == 40
    assert res["result"]["biggest_bottleneck"] == "click_from_impression"


def test_compare_shelf_placement() -> None:
    res = handle_tool(
        "compare_shelf_placement",
        {"impressions": 10000, "baseline_slot": "search_top", "target_slot": "featured_grid"},
    )
    assert res["ok"] is True
    assert res["result"]["incremental_installs"] > 0
    assert res["result"]["install_lift_pct"] > 100.0


def test_plan_featured_rotation_fairness() -> None:
    cands = [
        {"slug": "plug-a", "ctr_pct": 8.0, "install_pct": 30.0, "d30_pct": 40.0},
        {"slug": "plug-b", "ctr_pct": 6.0, "install_pct": 25.0, "d30_pct": 35.0},
        {"slug": "plug-c", "ctr_pct": 5.0, "install_pct": 20.0, "d30_pct": 30.0},
        {"slug": "plug-d", "ctr_pct": 4.0, "install_pct": 20.0, "d30_pct": 25.0},
    ]
    res = handle_tool(
        "plan_featured_rotation",
        {"candidates": cands, "weeks": 4, "slots_per_week": 2, "max_appearances_per_plugin": 2},
    )
    assert res["ok"] is True
    assert res["result"]["summary"]["unique_plugins_featured"] == 4
    assert res["result"]["summary"]["slots_filled"] == 8


def test_model_retention_cohort() -> None:
    res = handle_tool(
        "model_retention_cohort",
        {"monthly_new_installs": 100, "months": 6, "monthly_retention_rate": 0.75},
    )
    assert res["ok"] is True
    assert res["result"]["ending_active_base"] > 300.0
    assert res["result"]["steady_state_ratio"] == 4.0


def test_render_usage_sim_report() -> None:
    res = handle_tool("render_usage_sim_report", {"impressions": 10000, "title": "Wave 24 Funnel"})
    assert res["ok"] is True
    assert "# Wave 24 Funnel" in res["result"]["markdown"]
    assert "Primary bottleneck" in res["result"]["markdown"]


def test_errors() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("simulate_discovery_funnel", {"impressions": -1})["ok"] is False
    assert handle_tool("compare_shelf_placement", {"impressions": 100, "baseline_slot": "nope", "target_slot": "hero_banner"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5
    assert main(["--tool", "simulate_discovery_funnel", "--args", "{broken"]) == 2
    assert json.loads(capsys.readouterr().out)["ok"] is False
    assert main(["--tool", "simulate_discovery_funnel", "--args", json.dumps({"impressions": 5000})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["stages"]["impressions"] == 5000
