"""Tests for plugin-tag-taxonomy plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import plugin_tag_taxonomy as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

CATALOG = [
    {
        "id": "superai-good",
        "category": "插件市场与管理",
        "intent_tags": ["registry", "diff", "sync", "changelog", "注册表", "变更日志"],
    },
    {
        "id": "superai-weak",
        "category": "插件市场与管理",
        "intent_tags": ["tool", "plugin"],
    },
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-plugin-tag-taxonomy"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_normalize_intent_tags() -> None:
    res = mod.normalize_intent_tags(["Sec_Audit", "security-check", "权限审计", "plugin"])
    assert "security-audit" in res["normalized"]
    assert len(res["dropped_duplicates"]) == 1
    assert res["generic_tags"] == ["plugin"]


def test_cluster_synonym_tags() -> None:
    res = mod.cluster_synonym_tags(["lint", "linter", "format", "formatter", "chart", "charts"])
    assert res["cluster_count"] == 3
    canons = {c["canonical"] for c in res["clusters"]}
    assert "linter" in canons
    assert "formatter" in canons


def test_audit_catalog_tagging() -> None:
    res = mod.audit_catalog_tagging(CATALOG, min_tags=6, max_tags=10)
    assert res["healthy_count"] == 1
    assert res["issue_count"] == 1
    flags = res["issues"][0]["flags"]
    assert any("under_tagged" in f for f in flags)
    assert "missing_bilingual_tags" in flags
    assert "only_generic_tags" in flags


def test_compute_category_coverage() -> None:
    res = mod.compute_category_coverage(CATALOG)
    assert res["category_count"] == 1
    stats = res["categories"]["插件市场与管理"]
    assert stats["plugin_count"] == 2
    assert stats["bilingual_ratio"] == 0.5


def test_suggest_tag_improvements() -> None:
    res = mod.suggest_tag_improvements({"id": "superai-weak", "slug": "sql-lint", "intent_tags": ["tool", "fmt"]})
    assert "formatter" in res["recommended_tags"]
    assert len(res["suggestions"]) >= 3


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("normalize_intent_tags", {"tags": ["mcp", "schema"]})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "normalize_intent_tags"

    assert mod.handle_tool("normalize_intent_tags", {"tags": "bad"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "normalize_intent_tags", "--args", json.dumps({"tags": ["FMT", "format"]})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["normalized"] == ["formatter"]

    assert mod.main(["--tool", "normalize_intent_tags", "--args", "{bad"]) == 2
