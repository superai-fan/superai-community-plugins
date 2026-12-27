"""Tests for catalog-dupe-scan plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import catalog_dupe_scan as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

CATALOG = [
    {"id": "superai-sql-fmt", "slug": "sql-fmt", "name_en": "SQL Formatter", "summary_en": "Format SQL queries cleanly offline.", "intent_tags": ["sql", "format", "query"]},
    {"id": "superai-sql-format", "slug": "sql-format", "name_en": "SQL Formatter Pro", "summary_en": "Format SQL queries cleanly.", "intent_tags": ["sql", "format", "query"]},
    {"id": "superai-svg-chart", "slug": "svg-chart", "name_en": "SVG Chart Forge", "summary_en": "Generate accessible SVG charts.", "intent_tags": ["svg", "chart", "visual"]},
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-catalog-dupe-scan"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_compare_plugin_pair() -> None:
    high = mod.compare_plugin_pair(CATALOG[0], CATALOG[1])
    assert high["overall_similarity"] >= 0.65
    assert high["classification"] == "high_overlap"

    low = mod.compare_plugin_pair(CATALOG[0], CATALOG[2])
    assert low["classification"] == "distinct"


def test_scan_and_cluster_duplicates() -> None:
    scan = mod.scan_duplicate_plugins(CATALOG, threshold=0.45)
    assert scan["flagged_pair_count"] == 1

    clusters = mod.cluster_overlapping_plugins(CATALOG, threshold=0.45)
    assert clusters["cluster_count"] == 1
    assert clusters["clusters"][0]["members"] == ["superai-sql-fmt", "superai-sql-format"]


def test_check_new_plugin_collision() -> None:
    cand = {"id": "superai-sql-fmt-v2", "slug": "sql-fmt", "name_en": "SQL Formatter", "intent_tags": ["sql"]}
    res = mod.check_new_plugin_collision(cand, CATALOG)
    assert res["has_collision"] is True
    assert res["matches"][0]["classification"] == "exact_duplicate"


def test_render_dupe_scan_report() -> None:
    rep = mod.render_dupe_scan_report(CATALOG, threshold=0.45, title="Wave 15 Dupe Check")
    assert "# Wave 15 Dupe Check" in rep["markdown"]
    assert "superai-sql-fmt" in rep["markdown"]


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("compare_plugin_pair", {"plugin_a": CATALOG[0], "plugin_b": CATALOG[2]})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "compare_plugin_pair"

    assert mod.handle_tool("scan_duplicate_plugins", {"catalog": "bad"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "scan_duplicate_plugins", "--args", json.dumps({"catalog": CATALOG})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["flagged_pair_count"] == 1

    assert mod.main(["--tool", "scan_duplicate_plugins", "--args", "{bad"]) == 2


def test_scan_empty_or_single_plugin() -> None:
    assert mod.scan_duplicate_plugins([])["flagged_pair_count"] == 0
    assert mod.scan_duplicate_plugins([CATALOG[0]])["flagged_pair_count"] == 0
