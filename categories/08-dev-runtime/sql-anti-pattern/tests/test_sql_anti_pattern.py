"""Tests for sql-anti-pattern plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import sql_anti_pattern as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-sql-anti-pattern"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert len(manifest["intent_tags"]) == len({t.lower() for t in manifest["intent_tags"]})


def test_lint_query_detects_all_rules() -> None:
    sql = (
        "SELECT DISTINCT * FROM orders "
        "WHERE LOWER(email) = 'a@example.test' "
        "AND code LIKE '%end' "
        "AND tenant_id = 1 OR region = 'us' "
        "AND deleted_at = NULL "
        "AND user_id NOT IN (SELECT id FROM banned) "
        "UNION SELECT * FROM archive "
        "LIMIT 20 OFFSET 500;"
    )
    out = mod.handle_tool("lint_query", {"sql": sql, "max_offset": 100})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    codes = {f["code"] for f in out["result"]["findings"]}
    assert {"SA001", "SA002", "SA003", "SA004", "SA005", "SA006", "SA007", "SA008", "SA009"}.issubset(codes)


def test_clean_query_gets_grade_a() -> None:
    sql = "SELECT id, status FROM orders WHERE tenant_id = 7 AND created_at >= '2026-01-01' ORDER BY id LIMIT 20;"
    out = mod.handle_tool("lint_query", {"sql": sql})
    assert out["ok"] is True
    assert out["result"]["score"] == 100
    assert out["result"]["grade"] == "A"


def test_check_sargability_and_correctness() -> None:
    sql = "SELECT id FROM users WHERE LOWER(name) = 'a' AND id NOT IN (SELECT uid FROM blocked);"
    assert mod.handle_tool("check_sargability", {"sql": sql})["result"]["sargable"] is False
    assert mod.handle_tool("check_correctness", {"sql": sql})["result"]["safe"] is False


def test_lint_batch_ranks_worst_first() -> None:
    queries = {
        "good": "SELECT id FROM t WHERE id = 1;",
        "bad": "SELECT * FROM t WHERE deleted_at = NULL AND name LIKE '%x';",
    }
    out = mod.handle_tool("lint_batch", {"queries": queries})
    assert out["ok"] is True
    assert out["result"]["queries"][0]["name"] == "bad"


def test_explain_rule_and_errors() -> None:
    assert mod.handle_tool("explain_rule", {})["result"]["count"] == 12
    assert mod.handle_tool("explain_rule", {"code": "sa004"})["ok"] is True
    assert mod.handle_tool("explain_rule", {"code": "SA999"})["ok"] is False
    assert mod.handle_tool("lint_query", {"sql": "   "})["ok"] is False
    assert mod.handle_tool("lint_batch", {"queries": {}})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_new_rules_and_suggest_rewrites() -> None:
    sql = "SELECT id FROM users, profiles WHERE age + 1 > 20 ORDER BY RANDOM();"
    out = mod.handle_tool("suggest_rewrites", {"sql": sql})
    assert out["ok"] is True
    codes = {s["code"] for s in out["result"]["suggestions"]}
    assert {"SA010", "SA011", "SA012"}.issubset(codes)


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 6

    sql = "SELECT id FROM users WHERE id = 1;"
    assert mod.main(["--tool", "lint_query", "--args", json.dumps({"sql": sql})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["grade"] == "A"


def test_union_all_not_flagged() -> None:
    sql = "SELECT id FROM a UNION ALL SELECT id FROM b;"
    out = mod.lint_query(sql)
    assert "SA009" not in out["counts_by_code"]
