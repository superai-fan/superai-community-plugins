"""Tests for registry-stats-hub plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import registry_stats_hub as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

CATALOG = [
    {"id": "p1", "category": "CatA", "execution_mode": "local_bridge", "effective_loc": 300, "test_count": 8},
    {"id": "p2", "category": "CatA", "execution_mode": "cloud_mcp", "effective_loc": 350, "test_count": 9},
    {"id": "p3", "category": "CatB", "execution_mode": "local_bridge", "effective_loc": 200, "test_count": 6},
    {"id": "p4", "category": "CatB", "execution_mode": "hybrid", "effective_loc": 400, "test_count": 10},
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-registry-stats-hub"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_compute_category_gini() -> None:
    bal = mod.compute_category_gini(CATALOG)
    assert bal["gini"] == 0.0
    assert bal["balance_grade"] == "balanced"

    skewed = [{"id": f"x{i}", "category": "Big"} for i in range(10)] + [{"id": "y", "category": "Small"}]
    sk = mod.compute_category_gini(skewed)
    assert sk["gini"] > 0.35
    assert sk["balance_grade"] == "skewed"


def test_compute_mode_mix() -> None:
    res = mod.compute_mode_mix(CATALOG)
    assert res["mode_count"] == 3
    assert res["counts"]["local_bridge"] == 2
    assert res["normalized_entropy"] > 0.9


def test_compute_quality_distributions() -> None:
    res = mod.compute_quality_distributions(CATALOG, min_loc=220, min_tests=8)
    assert res["total_effective_loc"] == 1250
    assert res["total_tests"] == 33
    assert res["below_loc_floor"] == ["p3"]
    assert res["below_test_floor"] == ["p3"]


def test_find_underserved_categories() -> None:
    res = mod.find_underserved_categories(CATALOG, target_per_category=3, expected_categories=["CatA", "CatB", "CatC"])
    assert res["underserved_count"] == 3
    assert res["underserved"][0]["category"] == "CatC"
    assert res["underserved"][0]["deficit"] == 3


def test_render_registry_stats_report() -> None:
    rep = mod.render_registry_stats_report(CATALOG, title="Wave 14 Rollup", target_per_category=3)
    assert "# Wave 14 Rollup" in rep["markdown"]
    assert "## Underserved Categories" in rep["markdown"]


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("compute_category_gini", {"catalog": CATALOG})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "compute_category_gini"

    assert mod.handle_tool("compute_category_gini", {"catalog": "bad"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "compute_category_gini", "--args", json.dumps({"catalog": CATALOG})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["gini"] == 0.0

    assert mod.main(["--tool", "compute_category_gini", "--args", "{bad"]) == 2
