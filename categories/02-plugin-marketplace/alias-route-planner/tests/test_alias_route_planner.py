"""Tests for alias-route-planner plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import alias_route_planner as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

CATALOG = [
    {
        "id": "superai-sql-fmt",
        "slug": "sql-fmt",
        "name_en": "SQL Formatter",
        "summary_en": "Pretty print and indent SQL queries.",
        "intent_tags": ["sql", "query", "formatter", "格式化"],
    },
    {
        "id": "superai-sql-explain",
        "slug": "sql-explain",
        "name_en": "SQL Explain Advisor",
        "summary_en": "Analyze query execution plans and recommend indexes.",
        "intent_tags": ["sql", "query", "explain", "索引"],
    },
    {
        "id": "superai-svg-chart",
        "slug": "svg-chart",
        "name_en": "SVG Chart Forge",
        "summary_en": "Render accessible bar and line charts in SVG.",
        "intent_tags": ["svg", "chart", "图表"],
    },
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-alias-route-planner"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["zero_trust_verified"] is True


def test_compute_tag_overlap_matrix() -> None:
    res = mod.compute_tag_overlap_matrix(CATALOG, min_jaccard=0.2)
    assert res["collision_pair_count"] == 1
    pair = res["collisions"][0]
    assert {pair["plugin_a"], pair["plugin_b"]} == {"superai-sql-fmt", "superai-sql-explain"}
    assert set(pair["shared_tags"]) == {"sql", "query"}


def test_detect_query_ambiguity() -> None:
    res = mod.detect_query_ambiguity(CATALOG, ["sql", "svg chart", "zzz-nonexistent"])
    assert res["ambiguous_count"] == 1
    assert res["results"][0]["ambiguous"] is True
    assert res["results"][1]["ambiguous"] is False
    assert res["results"][2]["no_match"] is True


def test_suggest_disambiguating_tags() -> None:
    res = mod.suggest_disambiguating_tags(CATALOG, min_jaccard=0.2, max_suggestions=3)
    assert res["colliding_pairs"] == 1
    assert "superai-sql-fmt" in res["suggestions"]
    assert "superai-sql-explain" in res["suggestions"]
    assert len(res["suggestions"]["superai-sql-fmt"]) >= 1


def test_evaluate_routing_accuracy() -> None:
    labeled = [
        {"query": "formatter 格式化", "expected_plugin": "superai-sql-fmt"},
        {"query": "explain indexes", "expected_plugin": "superai-sql-explain"},
        {"query": "svg 图表", "expected_plugin": "superai-svg-chart"},
    ]
    res = mod.evaluate_routing_accuracy(CATALOG, labeled, top_k=2)
    assert res["top1_accuracy"] == 1.0
    assert res["topk_accuracy"] == 1.0
    assert res["mrr"] == 1.0
    assert res["failures"] == []


def test_build_alias_route_table() -> None:
    res = mod.build_alias_route_table(CATALOG)
    assert res["routes"]["formatter"] == "superai-sql-fmt"
    assert res["routes"]["svg"] == "superai-svg-chart"
    assert "sql" in res["collisions"]
    assert "query" in res["collisions"]


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("build_alias_route_table", {"catalog": CATALOG})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "build_alias_route_table"

    assert mod.handle_tool("compute_tag_overlap_matrix", {"catalog": []})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "build_alias_route_table", "--args", json.dumps({"catalog": CATALOG})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["collision_count"] == 2

    assert mod.main(["--tool", "build_alias_route_table", "--args", "{bad"]) == 2
