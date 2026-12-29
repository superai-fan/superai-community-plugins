"""Tests for registry-quota-sim."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-registry-quota-sim"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_project_storage_growth() -> None:
    res = handle_tool(
        "project_storage_growth",
        {
            "current_plugins": 500,
            "monthly_growth_rate": 0.1,
            "months": 6,
            "avg_bundle_mb": 1.0,
            "versions_retained": 4,
            "mirror_regions": 3,
            "dedup_ratio": 0.2,
        },
    )
    assert res["ok"] is True
    summary = res["result"]["summary"]
    assert summary["start_plugins"] == 500
    assert summary["end_plugins"] > 880
    assert len(res["result"]["timeline"]) == 7
    assert summary["end_replicated_gb"] > summary["end_primary_gb"] * 2.9


def test_estimate_search_index_ram_with_and_without_trigrams() -> None:
    with_tri = handle_tool("estimate_search_index_ram", {"plugin_count": 1000, "enable_trigrams": True})
    no_tri = handle_tool("estimate_search_index_ram", {"plugin_count": 1000, "enable_trigrams": False})
    assert with_tri["ok"] is True and no_tri["ok"] is True
    assert with_tri["result"]["layers_mb"]["trigram_index_mb"] > 0
    assert no_tri["result"]["layers_mb"]["trigram_index_mb"] == 0.0
    assert with_tri["result"]["recommended_ram_mb"] > no_tri["result"]["recommended_ram_mb"]


def test_model_egress_bandwidth() -> None:
    res = handle_tool(
        "model_egress_bandwidth",
        {
            "plugin_count": 600,
            "monthly_installs_per_plugin": 1000,
            "avg_bundle_mb": 0.5,
            "cdn_hit_ratio": 0.8,
            "peak_factor": 5.0,
        },
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["total_monthly_downloads"] == 600000
    assert abs(data["gross_egress_gb"] - (data["cdn_egress_gb"] + data["origin_egress_gb"])) < 0.01
    assert data["origin_egress_gb"] < data["cdn_egress_gb"]
    assert data["peak_rps"] > data["avg_rps"]


def test_evaluate_tier_headroom_alerts_and_exhaustion() -> None:
    res = handle_tool(
        "evaluate_tier_headroom",
        {
            "current_plugins": 500,
            "monthly_growth_rate": 0.25,
            "months": 6,
            "avg_bundle_mb": 2.0,
            "versions_retained": 5,
            "mirror_regions": 3,
            "monthly_installs_per_plugin": 500,
            "tier_limits": {"storage_gb": 20.0, "ram_gb": 2.0, "egress_gb": 200.0},
        },
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["overall_status"] == "exceeded"
    assert data["alerts"]["storage_gb"] == "exceeded"
    assert data["exhaustion_month"]["storage_gb"] is not None


def test_evaluate_tier_headroom_healthy() -> None:
    res = handle_tool(
        "evaluate_tier_headroom",
        {
            "current_plugins": 100,
            "monthly_growth_rate": 0.02,
            "months": 3,
            "monthly_installs_per_plugin": 50,
            "tier_limits": {"storage_gb": 500.0, "ram_gb": 16.0, "egress_gb": 5000.0},
        },
    )
    assert res["ok"] is True
    assert res["result"]["overall_status"] == "ok"
    assert all(v is None for v in res["result"]["exhaustion_month"].values())


def test_render_capacity_plan() -> None:
    res = handle_tool(
        "render_capacity_plan",
        {
            "current_plugins": 540,
            "tier_limits": {"storage_gb": 100.0, "ram_gb": 4.0, "egress_gb": 500.0},
            "title": "Q1 Registry Quota Plan",
        },
    )
    assert res["ok"] is True
    md = res["result"]["markdown"]
    assert "# Q1 Registry Quota Plan" in md
    assert "`storage_gb`" in md
    assert "`ram_gb`" in md
    assert "`egress_gb`" in md


def test_errors_and_cli(capsys) -> None:
    assert handle_tool("bad_tool", {})["ok"] is False
    assert handle_tool("project_storage_growth", {"current_plugins": 10, "dedup_ratio": 1.0})["ok"] is False
    assert handle_tool("model_egress_bandwidth", {"plugin_count": 10, "monthly_installs_per_plugin": 1, "cdn_hit_ratio": 1.5})["ok"] is False
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 5
    assert main(["--tool", "estimate_search_index_ram", "--args", "{broken"]) == 2
    assert main(["--tool", "estimate_search_index_ram", "--args", json.dumps({"plugin_count": 200})]) == 0
