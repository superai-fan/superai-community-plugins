"""Tests for superai-sql-cte-recursive."""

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
    assert data["id"] == PLUGIN_ID == "superai-sql-cte-recursive"
    assert data["slug"] == "sql-cte-recursive"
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


def test_audit_recursive_sql_flags_unsafe_cte() -> None:
    sql = (
        "WITH RECURSIVE tree AS ("
        "SELECT id, parent_id, id::text AS path FROM nodes "
        "UNION ALL "
        "SELECT n.id, n.parent_id, t.path || '/' || n.id FROM nodes n JOIN tree t ON n.parent_id = t.id"
        ") SELECT * FROM tree;"
    )
    res = handle_tool("audit_recursive_sql", {"sql": sql})
    assert res["ok"] is True
    assert res["plugin_id"] == PLUGIN_ID
    rules = set(res["result"]["by_rule"].keys())
    assert {"RC001", "RC002", "RC004", "RC005"}.issubset(rules)


def test_audit_recursive_sql_safe_with_cycle_and_limit() -> None:
    sql = (
        "WITH RECURSIVE tree AS ("
        "SELECT id, parent_id, 0 AS depth FROM nodes WHERE parent_id IS NULL "
        "UNION ALL "
        "SELECT n.id, n.parent_id, t.depth + 1 FROM nodes n JOIN tree t ON n.parent_id = t.id WHERE t.depth < 10"
        ") CYCLE id SET is_cycle USING path "
        "SELECT * FROM tree LIMIT 100;"
    )
    res = handle_tool("audit_recursive_sql", {"sql": sql})
    assert res["ok"] is True
    assert res["result"]["finding_count"] == 0
    assert res["result"]["score"] == 100


def test_audit_recursive_sql_structural_rules() -> None:
    no_union = "WITH RECURSIVE bad AS (SELECT id FROM items) SELECT * FROM bad LIMIT 10;"
    r1 = handle_tool("audit_recursive_sql", {"sql": no_union})
    assert "RC003" in r1["result"]["by_rule"]

    no_self = "WITH RECURSIVE wasted AS (SELECT 1 UNION SELECT 2) SELECT * FROM wasted LIMIT 10;"
    r2 = handle_tool("audit_recursive_sql", {"sql": no_self})
    assert "RC006" in r2["result"]["by_rule"]


def test_extract_recursive_ctes() -> None:
    sql = (
        "WITH RECURSIVE g AS ("
        "SELECT id, 0 AS depth FROM nodes UNION "
        "SELECT n.id, g.depth + 1 FROM nodes n JOIN g ON n.parent_id = g.id WHERE g.depth < 5"
        ") SELECT * FROM g LIMIT 50;"
    )
    res = handle_tool("extract_recursive_ctes", {"sql": sql})
    assert res["ok"] is True
    assert res["result"]["cte_count"] == 1
    assert res["result"]["has_outer_limit"] is True
    assert res["result"]["ctes"][0]["has_depth_guard"] is True
    assert res["result"]["ctes"][0]["union_kind"] == "UNION"


def test_suggest_safe_guards() -> None:
    sql = (
        "WITH RECURSIVE t AS ("
        "SELECT id FROM n UNION ALL SELECT n.id FROM n JOIN t ON n.p = t.id"
        ") SELECT * FROM t;"
    )
    res = handle_tool("suggest_safe_guards", {"sql": sql, "max_depth": 8})
    assert res["ok"] is True
    assert res["result"]["suggestion_count"] == 1
    assert "depth < 8" in res["result"]["suggestions"][0]["depth_guard"]
    assert "CYCLE" in res["result"]["suggestions"][0]["cycle_clause"]


def test_audit_recursive_batch_and_risk() -> None:
    queries = [
        {"name": "safe", "sql": "SELECT 1;"},
        {"name": "unsafe", "sql": "WITH RECURSIVE t AS (SELECT id FROM n UNION ALL SELECT n.id FROM n JOIN t ON n.p = t.id) SELECT * FROM t;"},
    ]
    res = handle_tool("audit_recursive_batch", {"queries": queries})
    assert res["ok"] is True
    assert res["result"]["ranked_queries"][0]["name"] == "unsafe"
    risk = handle_tool("score_recursion_risk", {"sql": queries[1]["sql"]})
    assert risk["result"]["risk_tier"] == "high_risk"


def test_error_handling() -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("audit_recursive_sql", {"sql": "   "})["ok"] is False
    assert handle_tool("suggest_safe_guards", {"sql": "SELECT 1;", "max_depth": 0})["ok"] is False
    assert handle_tool("audit_recursive_batch", {"queries": []})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 5
    payload = json.dumps({"sql": "SELECT id FROM items LIMIT 10;"})
    assert main(["--tool", "audit_recursive_sql", "--args", payload]) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert invoked["result"]["score"] == 100
    assert main(["--tool", "audit_recursive_sql", "--args", "{bad"]) == 1
