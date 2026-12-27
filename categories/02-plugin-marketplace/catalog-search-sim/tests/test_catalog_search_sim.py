"""Tests for catalog-search-sim plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import catalog_search_sim as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

CATALOG = [
    {"id": "superai-sql-fmt", "slug": "sql-fmt", "name_en": "SQL Formatter", "intent_tags": ["sql", "format", "格式化"], "summary_en": "Format SQL queries."},
    {"id": "superai-svg-chart", "slug": "svg-chart", "name_en": "SVG Chart", "intent_tags": ["svg", "chart", "图表"], "summary_en": "Render SVG charts."},
]

LABELED = [
    {"query": "sql format", "expected_ids": ["superai-sql-fmt"]},
    {"query": "svg 图表", "expected_ids": ["superai-svg-chart"]},
    {"query": "pretty query", "expected_ids": ["superai-sql-fmt"]},
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-catalog-search-sim"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_run_search_benchmark() -> None:
    res = mod.run_search_benchmark(CATALOG, ["sql", "nonexistent"], top_k=2)
    assert res["results"][0]["top_hits"][0]["id"] == "superai-sql-fmt"
    assert res["results"][1]["hit_count"] == 0


def test_compute_ir_metrics() -> None:
    res = mod.compute_ir_metrics(CATALOG, LABELED, top_k=2)
    assert res["query_count"] == 3
    assert res["hit_at_1"] >= 0.6
    assert 0.0 <= res["mrr"] <= 1.0
    assert 0.0 <= res["ndcg_at_k"] <= 1.0


def test_find_zero_result_queries() -> None:
    res = mod.find_zero_result_queries(CATALOG, ["sql", "quantum banana"], min_score=0.5)
    assert res["missed_count"] == 1
    assert res["missed"][0]["query"] == "quantum banana"


def test_suggest_tag_boosts_and_compare() -> None:
    queries = [{"query": "database beautify", "expected_ids": ["superai-sql-fmt"]}]
    boost = mod.suggest_tag_boosts(CATALOG, queries)
    assert boost["affected_plugins"] == 1
    assert "superai-sql-fmt" in boost["suggestions"]

    improved = [
        dict(CATALOG[0], intent_tags=CATALOG[0]["intent_tags"] + ["database beautify"]),
        CATALOG[1],
    ]
    cmp_res = mod.compare_search_configs(CATALOG, improved, queries, top_k=2)
    assert cmp_res["delta"]["mrr"] > 0.0
    assert cmp_res["delta"]["zero_result_rate"] < 0.0


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("run_search_benchmark", {"catalog": CATALOG, "queries": ["sql"]})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "run_search_benchmark"

    assert mod.handle_tool("compute_ir_metrics", {"catalog": CATALOG, "labeled_queries": []})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "compute_ir_metrics", "--args", json.dumps({"catalog": CATALOG, "labeled_queries": LABELED[:2]})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["hit_at_1"] == 1.0

    assert mod.main(["--tool", "compute_ir_metrics", "--args", "{bad"]) == 2


def test_ndcg_perfect_ranking() -> None:
    res = mod.compute_ir_metrics(CATALOG, LABELED[:2], top_k=2)
    assert res["ndcg_at_k"] == 1.0
    assert res["zero_result_rate"] == 0.0
