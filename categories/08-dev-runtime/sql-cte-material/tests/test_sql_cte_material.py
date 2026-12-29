"""Tests for superai-sql-cte-material."""

from __future__ import annotations

import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

PLUGIN_DIR = Path(__file__).resolve().parents[1]
EXPECTED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_contract() -> None:
    data = json.loads((PLUGIN_DIR / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(data.keys()) == EXPECTED_MANIFEST_KEYS
    assert data["id"] == PLUGIN_ID == "superai-sql-cte-material"
    assert data["slug"] == "sql-cte-material"
    assert data["category"] == "开发与运行时"
    assert data["execution_mode"] == "cloud_mcp"
    assert data["zero_trust_verified"] is True
    tags = data["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.lower() for t in tags})
    assert all(len(t) <= 40 for t in tags)
    assert 12 <= len(data["summary_en"]) <= 280
    assert 8 <= len(data["summary_zh"]) <= 200
    assert len(TOOL_SPEC) == 5


def test_analyze_query_complexity_detects_all_rules() -> None:
    sql = (
        "WITH active AS (SELECT id FROM users WHERE status = 'ok') "
        "SELECT * FROM active a1 "
        "JOIN active a2 ON a1.id = a2.id "
        "JOIN orders o ON o.user_id = a1.id "
        "JOIN payments p ON p.order_id = o.id "
        "CROSS JOIN flags f "
        "WHERE LOWER(o.code) LIKE '%abc' "
        "AND a1.id IN (SELECT id FROM (SELECT id FROM (SELECT id FROM temp_ids) t1) t2);"
    )
    res = handle_tool("analyze_query_complexity", {"sql": sql, "max_joins": 3, "max_nesting": 2})
    assert res["ok"] is True
    assert res["plugin_id"] == PLUGIN_ID
    rules = set(res["result"]["by_rule"].keys())
    assert {"QM001", "QM002", "QM003", "QM004", "QM005", "QM006"}.issubset(rules)


def test_analyze_query_complexity_clean_passes() -> None:
    sql = "SELECT id, total FROM orders WHERE created_at >= '2026-01-01';"
    res = handle_tool("analyze_query_complexity", {"sql": sql})
    assert res["ok"] is True
    assert res["result"]["finding_count"] == 0
    assert res["result"]["score"] == 100


def test_audit_query_batch_ranking() -> None:
    queries = [
        {"name": "fast", "sql": "SELECT id FROM orders WHERE id = 1;"},
        {"name": "slow", "sql": "SELECT * FROM orders CROSS JOIN users;"},
    ]
    res = handle_tool("audit_query_batch", {"queries": queries})
    assert res["ok"] is True
    assert res["result"]["ranked_queries"][0]["name"] == "slow"


def test_check_cte_materialization() -> None:
    sql = (
        "WITH hot AS (SELECT id FROM items), cold AS (SELECT id FROM tags) "
        "SELECT h1.id FROM hot h1 JOIN hot h2 ON h1.id = h2.id JOIN cold c ON c.id = h1.id;"
    )
    res = handle_tool("check_cte_materialization", {"sql": sql})
    assert res["ok"] is True
    assert res["result"]["cte_count"] == 2
    assert res["result"]["materialization_candidates"] == 1
    by_name = {c["cte"]: c for c in res["result"]["ctes"]}
    assert by_name["hot"]["suggested_hint"] == "AS MATERIALIZED"
    assert by_name["cold"]["suggested_hint"] == "AS NOT MATERIALIZED"


def test_detect_join_risks() -> None:
    sql = "SELECT id FROM orders JOIN users;"
    res = handle_tool("detect_join_risks", {"sql": sql})
    assert res["ok"] is True
    assert res["result"]["risk_count"] == 1
    assert res["result"]["findings"][0]["rule"] == "QM001"


def test_suggest_query_rewrites() -> None:
    sql = "SELECT * FROM orders WHERE name LIKE '%widget';"
    res = handle_tool("suggest_query_rewrites", {"sql": sql})
    assert res["ok"] is True
    assert res["result"]["rewrite_count"] == 1
    assert "trigram" in res["result"]["rewrites"][0]["rewrite"]


def test_error_handling() -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("analyze_query_complexity", {"sql": "   "})["ok"] is False
    assert handle_tool("audit_query_batch", {"queries": []})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 5
    payload = json.dumps({"sql": "SELECT id FROM logs WHERE status = 'ok';"})
    assert main(["--tool", "analyze_query_complexity", "--args", payload]) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert invoked["result"]["score"] == 100
    assert main(["--tool", "analyze_query_complexity", "--args", "{bad"]) == 1
