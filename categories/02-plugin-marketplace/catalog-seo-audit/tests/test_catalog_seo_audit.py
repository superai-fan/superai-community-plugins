"""Tests for catalog-seo-audit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import catalog_seo_audit as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

GOOD_LISTING = {
    "id": "superai-json-lint",
    "name_en": "JSON Schema Validator",
    "name_zh": "JSON 契约校验器",
    "summary_en": "Validate JSON schemas offline and generate clear structured error reports for tool developers.",
    "summary_zh": "离线校验 JSON 契约并为工具开发者生成清晰的结构化错误报告。",
    "intent_tags": ["json", "schema", "validator", "校验"],
}

WEAK_LISTING = {
    "id": "superai-magic",
    "name_en": "Magic",
    "name_zh": "魔法",
    "summary_en": "A revolutionary cutting-edge tool.",
    "summary_zh": "超强工具",
    "intent_tags": ["special"],
}


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-catalog-seo-audit"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_audit_listing_copy_good_and_weak() -> None:
    good = mod.audit_listing_copy(GOOD_LISTING)
    assert good["score"] >= 90
    assert good["grade"] == "A"
    assert good["buzzwords"] == []

    weak = mod.audit_listing_copy(WEAK_LISTING)
    assert weak["score"] < 50
    assert "revolutionary" in weak["buzzwords"]


def test_check_en_zh_copy_parity() -> None:
    ok = mod.check_en_zh_copy_parity("Validate JSON and SQL offline.", "离线校验 JSON 与 SQL。")
    assert ok["balanced"] is True

    bad = mod.check_en_zh_copy_parity("Validate JSON and SQL offline.", "离线校验。")
    assert bad["balanced"] is False
    assert set(bad["missing_acronyms_in_zh"]) == {"JSON", "SQL"}


def test_detect_duplicate_descriptions() -> None:
    catalog = [
        {"id": "a", "summary_en": "Offline SQL query formatter and linter for developers."},
        {"id": "b", "summary_en": "Offline SQL query formatter and linter for teams."},
        {"id": "c", "summary_en": "Render accessible SVG bar and line charts."},
    ]
    res = mod.detect_duplicate_descriptions(catalog, min_jaccard=0.65)
    assert res["duplicate_pair_count"] == 1
    assert {res["pairs"][0]["plugin_a"], res["pairs"][0]["plugin_b"]} == {"a", "b"}


def test_score_catalog_seo_and_suggestions() -> None:
    res = mod.score_catalog_seo([GOOD_LISTING, WEAK_LISTING])
    assert res["total_listings"] == 2
    assert res["listings"][0]["plugin_id"] == "superai-magic"

    sug = mod.suggest_copy_improvements(WEAK_LISTING)
    assert sug["recommendation_count"] >= 4


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("check_en_zh_copy_parity", {"summary_en": "Parse AST nodes.", "summary_zh": "解析 AST 节点。"})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "check_en_zh_copy_parity"

    assert mod.handle_tool("audit_listing_copy", {"listing": "bad"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "check_en_zh_copy_parity", "--args", json.dumps({"summary_en": "Parse JSON.", "summary_zh": "解析 JSON。"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["balanced"] is True

    assert mod.main(["--tool", "check_en_zh_copy_parity", "--args", "{bad"]) == 2


def test_audit_listing_copy_detects_missing_tag_keywords() -> None:
    listing = dict(GOOD_LISTING, intent_tags=["unrelated", "other"])
    res = mod.audit_listing_copy(listing)
    assert any("No English intent_tags" in i for i in res["issues"])
