"""Tests for sql-cte-refactor plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import sql_cte_refactor as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-sql-cte-refactor"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_analyze_deep_nested_subqueries() -> None:
    sql = "SELECT id FROM (SELECT id FROM (SELECT id FROM (SELECT id FROM orders)) ) WHERE id > 0"
    out = mod.handle_tool("analyze_sql_complexity", {"sql": sql, "max_depth": 2})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["max_nesting_depth"] == 3
    codes = {f["code"] for f in out["result"]["findings"]}
    assert {"CTE001", "CTE004"}.issubset(codes)


def test_find_unused_ctes() -> None:
    sql = (
        "WITH active AS (SELECT id FROM users),\n"
        "dead AS (SELECT * FROM legacy_logs)\n"
        "SELECT id FROM active;"
    )
    out = mod.handle_tool("find_unused_ctes", {"sql": sql})
    assert out["ok"] is True
    assert out["result"]["cte_count"] == 2
    assert out["result"]["unused_ctes"] == ["dead"]


def test_detect_duplicates() -> None:
    sql = (
        "SELECT a.id FROM (SELECT id FROM orders WHERE status = 'paid') a "
        "JOIN (SELECT id FROM orders WHERE status = 'paid') b ON a.id = b.id"
    )
    out = mod.handle_tool("detect_duplicates", {"sql": sql})
    assert out["ok"] is True
    assert out["result"]["duplicate_count"] == 1
    assert out["result"]["duplicates"][0]["occurrences"] == 2


def test_suggest_cte_outline_lifts_derived() -> None:
    sql = "SELECT u.id FROM (SELECT id FROM users WHERE active = 1) u"
    out = mod.handle_tool("suggest_cte_outline", {"sql": sql})
    assert out["ok"] is True
    assert out["result"]["lifted_count"] == 1
    assert out["result"]["outline_sql"].startswith("WITH\n")


def test_clean_cte_query_gets_grade_a() -> None:
    sql = "WITH paid AS (SELECT id, user_id FROM orders WHERE status = 'paid') SELECT id FROM paid;"
    out = mod.handle_tool("score_maintainability", {"sql": sql})
    assert out["ok"] is True
    assert out["result"]["score"] == 100
    assert out["result"]["grade"] == "A"


def test_error_handling_invalid_inputs() -> None:
    assert mod.handle_tool("analyze_sql_complexity", {"sql": "   "})["ok"] is False
    assert mod.handle_tool("find_unused_ctes", {"sql": 123})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    sql = "WITH x AS (SELECT id FROM items) SELECT id FROM x;"
    assert mod.main(["--tool", "score_maintainability", "--args", json.dumps({"sql": sql})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["grade"] == "A"
