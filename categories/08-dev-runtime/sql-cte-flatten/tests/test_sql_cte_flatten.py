"""Tests for superai-sql-cte-flatten."""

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
    assert data["id"] == PLUGIN_ID == "superai-sql-cte-flatten"
    assert data["slug"] == "sql-cte-flatten"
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


def test_audit_sql_hygiene_detects_all_rules() -> None:
    sql = (
        "WITH dead_cte AS (SELECT * FROM logs), "
        "wrap_cte AS (SELECT * FROM orders) "
        "SELECT DISTINCT id FROM wrap_cte unused_alias "
        "JOIN users u1 ON wrap_cte.uid = u1.id "
        "JOIN users u2 ON wrap_cte.uid = u2.id "
        "GROUP BY id;"
    )
    res = handle_tool("audit_sql_hygiene", {"sql": sql})
    assert res["ok"] is True
    assert res["plugin_id"] == PLUGIN_ID
    rules = set(res["result"]["by_rule"].keys())
    assert {"CF001", "CF002", "CF003", "CF004", "CF005"}.issubset(rules)


def test_audit_sql_hygiene_clean_scores_100() -> None:
    sql = (
        "WITH filtered AS (SELECT id, user_id FROM orders WHERE status = 'paid') "
        "SELECT flt.id FROM filtered flt WHERE flt.user_id = 42;"
    )
    res = handle_tool("audit_sql_hygiene", {"sql": sql})
    assert res["ok"] is True
    assert res["result"]["finding_count"] == 0
    assert res["result"]["score"] == 100


def test_find_unused_ctes() -> None:
    sql = (
        "WITH orphan_c AS (SELECT * FROM events), "
        "active_c AS (SELECT id FROM items WHERE active = 1) "
        "SELECT id FROM active_c;"
    )
    res = handle_tool("find_unused_ctes", {"sql": sql})
    assert res["ok"] is True
    assert res["result"]["cte_count"] == 2
    assert res["result"]["unused_ctes"] == ["orphan_c"]
    assert res["result"]["passthrough_ctes"] == ["orphan_c"]


def test_check_table_aliases() -> None:
    sql = "SELECT o.id FROM orders o JOIN items o ON o.id = o.order_id JOIN tags t ON t.id = o.id;"
    res = handle_tool("check_table_aliases", {"sql": sql})
    assert res["ok"] is True
    assert res["result"]["duplicate_aliases"] == ["o"]


def test_normalize_sql() -> None:
    sql = "select   id, name   from users   where active = 1 order by id limit 10"
    res = handle_tool("normalize_sql", {"sql": sql})
    assert res["ok"] is True
    norm = res["result"]["normalized_sql"]
    assert norm.startswith("SELECT id, name")
    assert "\nFROM users" in norm
    assert "\nWHERE active = 1" in norm


def test_score_readability() -> None:
    res = handle_tool("score_readability", {"sql": "SELECT id FROM items WHERE id = 1;"})
    assert res["ok"] is True
    assert res["result"]["grade"] == "A"


def test_error_handling() -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("audit_sql_hygiene", {"sql": "   "})["ok"] is False
    assert handle_tool("normalize_sql", {"sql": ""})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 5
    payload = json.dumps({"sql": "select id from users where id = 1"})
    assert main(["--tool", "normalize_sql", "--args", payload]) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert "SELECT id" in invoked["result"]["normalized_sql"]
    assert main(["--tool", "audit_sql_hygiene", "--args", "{bad"]) == 1
