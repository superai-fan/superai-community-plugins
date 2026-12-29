"""Tests for registry-shard-idx plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import registry_shard_idx as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

CATALOG = [
    {
        "id": "superai-sql-lint",
        "slug": "sql-lint",
        "name_en": "SQL Linter",
        "category": "工具与能力",
        "execution_mode": "cloud_mcp",
        "compat": ["superai", "mcp"],
        "intent_tags": ["sql", "lint", "校验"],
        "summary_en": "Lint SQL queries offline.",
    },
    {
        "id": "superai-sql-format",
        "slug": "sql-format",
        "name_en": "SQL Formatter",
        "category": "工具与能力",
        "execution_mode": "local_bridge",
        "compat": ["superai", "dsh"],
        "intent_tags": ["sql", "format", "格式化"],
        "summary_en": "Format SQL statements.",
    },
    {
        "id": "superai-perm-audit",
        "slug": "perm-audit",
        "name_en": "Permission Auditor",
        "category": "插件市场与管理",
        "execution_mode": "local_bridge",
        "compat": ["superai", "mcp", "dsh"],
        "intent_tags": ["security", "permissions", "权限审计"],
        "summary_en": "Audit plugin permissions.",
    },
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-registry-shard-idx"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_build_and_search_index_with_facets() -> None:
    idx = mod.build_inverted_index(CATALOG)
    assert idx["doc_count"] == 3
    all_sql = mod.search_index(idx, query="sql")
    assert all_sql["total"] == 2

    filtered = mod.search_index(idx, query="sql", execution_mode="local_bridge", compat="dsh")
    assert filtered["total"] == 1
    assert filtered["results"][0]["id"] == "superai-sql-format"

    cjk_hit = mod.search_index(idx, query="权限审计")
    assert cjk_hit["total"] == 1
    assert cjk_hit["results"][0]["id"] == "superai-perm-audit"


def test_search_pagination() -> None:
    idx = mod.build_inverted_index(CATALOG)
    p1 = mod.search_index(idx, query="", page=1, page_size=2)
    p2 = mod.search_index(idx, query="", page=2, page_size=2)
    assert p1["total"] == 3
    assert p1["total_pages"] == 2
    assert len(p1["results"]) == 2
    assert len(p2["results"]) == 1


def test_compute_facets() -> None:
    facets = mod.compute_facets(CATALOG, top_tags=3)
    assert facets["total_plugins"] == 3
    assert facets["category"]["工具与能力"] == 2
    assert facets["execution_mode"]["local_bridge"] == 2
    assert facets["top_tags"][0]["tag"] == "sql"


def test_suggest_query_completions() -> None:
    idx = mod.build_inverted_index(CATALOG)
    res = mod.suggest_query_completions(idx, prefix="sql")
    assert "sql" in res["suggestions"]
    assert "sql-lint" in res["suggestions"]
    assert "sql-format" in res["suggestions"]


def test_shard_registry_index() -> None:
    rr = mod.shard_registry_index(CATALOG, shard_count=2, strategy="round_robin")
    assert rr["total_plugins"] == 3
    assert sum(rr["shard_sizes"].values()) == 3
    assert rr["shard_sizes"]["shard-00"] == 2

    sh = mod.shard_registry_index(CATALOG, shard_count=3, strategy="sha256")
    sh2 = mod.shard_registry_index(list(reversed(CATALOG)), shard_count=3, strategy="sha256")
    assert sh["shards"] == sh2["shards"]


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("compute_facets", {"catalog": CATALOG})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "compute_facets"

    assert mod.handle_tool("shard_registry_index", {"catalog": CATALOG, "shard_count": 0})["ok"] is False
    assert mod.handle_tool("suggest_query_completions", {"index": {"vocabulary": []}, "prefix": ""})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "compute_facets", "--args", json.dumps({"catalog": CATALOG})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["total_plugins"] == 3

    assert mod.main(["--tool", "compute_facets", "--args", "{bad"]) == 2
