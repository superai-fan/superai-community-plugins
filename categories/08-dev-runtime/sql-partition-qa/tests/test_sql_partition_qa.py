"""Tests for superai-sql-partition-qa."""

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
    assert data["id"] == PLUGIN_ID == "superai-sql-partition-qa"
    assert data["slug"] == "sql-partition-qa"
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


def test_audit_partition_ddl_flags_risks() -> None:
    ddl = (
        "CREATE TABLE events (id BIGINT, created_at DATE, PRIMARY KEY (id)) "
        "PARTITION BY RANGE (YEAR(created_at)) ("
        "PARTITION p2025 VALUES LESS THAN (2026));"
    )
    res = handle_tool("audit_partition_ddl", {"ddl": ddl})
    assert res["ok"] is True
    assert res["plugin_id"] == PLUGIN_ID
    rules = {f["rule"] for f in res["result"]["findings"]}
    assert {"PT002", "PT003", "PT006"}.issubset(rules)

    unpart = handle_tool("audit_partition_ddl", {"ddl": "CREATE TABLE plain (id INT);"})
    assert unpart["ok"] is True
    assert unpart["result"]["partitioned"] is False
    assert unpart["result"]["findings"][0]["rule"] == "PT001"


def test_audit_partition_ddl_hash_and_list() -> None:
    ddl_hash = "CREATE TABLE orders (id INT) PARTITION BY HASH (id) PARTITIONS 10;"
    r1 = handle_tool("audit_partition_ddl", {"ddl": ddl_hash})
    assert r1["ok"] is True
    assert any(f["rule"] == "PT004" for f in r1["result"]["findings"])

    ddl_list = "CREATE TABLE logs (region VARCHAR(10)) PARTITION BY LIST (region) (PARTITION p_us VALUES IN ('us'));"
    r2 = handle_tool("audit_partition_ddl", {"ddl": ddl_list})
    assert r2["ok"] is True
    assert any(f["rule"] == "PT005" for f in r2["result"]["findings"])


def test_analyze_partition_skew() -> None:
    skewed = handle_tool(
        "analyze_partition_skew",
        {
            "partitions": [
                {"name": "p1", "rows": 100},
                {"name": "p2", "rows": 100},
                {"name": "p3", "rows": 100},
                {"name": "p4", "rows": 9700},
            ]
        },
    )
    assert skewed["ok"] is True
    assert skewed["result"]["verdict"] == "skewed"
    assert skewed["result"]["hot_partitions"] == ["p4"]
    assert skewed["result"]["gini"] > 0.5

    balanced = handle_tool(
        "analyze_partition_skew",
        {"partitions": [{"name": "p1", "rows": 500}, {"name": "p2", "rows": 520}]},
    )
    assert balanced["ok"] is True
    assert balanced["result"]["verdict"] == "balanced"


def test_check_query_pruning() -> None:
    queries = [
        "SELECT * FROM events WHERE created_at >= '2026-01-01'",
        "SELECT * FROM events WHERE YEAR(created_at) = 2026",
        "SELECT * FROM events WHERE status = 'ok'",
        "SELECT * FROM events",
        "SELECT * FROM events WHERE created_at >= '2026-01-01' OR status = 'err'",
    ]
    res = handle_tool("check_query_pruning", {"partition_key": "created_at", "queries": queries})
    assert res["ok"] is True
    statuses = [r["status"] for r in res["result"]["results"]]
    assert statuses == ["pruned", "non_sargable", "full_scan", "full_scan", "partial_pruning"]
    assert res["result"]["pruned_count"] == 1


def test_recommend_partition_strategy() -> None:
    assert handle_tool("recommend_partition_strategy", {"table_rows": 50_000})["result"]["strategy"] == "NONE"
    assert handle_tool(
        "recommend_partition_strategy",
        {"table_rows": 5_000_000, "has_timestamp_key": True, "retention_days": 30},
    )["result"]["strategy"] == "RANGE"
    assert handle_tool(
        "recommend_partition_strategy",
        {"table_rows": 5_000_000, "discrete_cardinality": 8},
    )["result"]["strategy"] == "LIST"
    assert handle_tool(
        "recommend_partition_strategy",
        {"table_rows": 50_000_000, "point_lookup_key": "user_id"},
    )["result"]["strategy"] == "HASH"


def test_plan_retention_drops() -> None:
    parts = ["events_202501", "events_202506", "events_202601", "events_default"]
    pg = handle_tool("plan_retention_drops", {"table": "events", "partitions": parts, "cutoff_yyyymm": "202512", "dialect": "postgres"})
    assert pg["ok"] is True
    assert pg["result"]["drop_candidates"] == ["events_202501", "events_202506"]
    assert pg["result"]["retained"] == ["events_202601"]
    assert pg["result"]["unmatched"] == ["events_default"]
    assert "DETACH PARTITION" in pg["result"]["plan_sql"]

    my = handle_tool("plan_retention_drops", {"table": "events", "partitions": parts, "cutoff_yyyymm": "202512", "dialect": "mysql"})
    assert "DROP PARTITION" in my["result"]["plan_sql"]


def test_error_handling() -> None:
    assert handle_tool("bad", {})["ok"] is False
    assert handle_tool("audit_partition_ddl", {"ddl": "   "})["ok"] is False
    assert handle_tool("analyze_partition_skew", {"partitions": []})["ok"] is False
    assert handle_tool("plan_retention_drops", {"table": "t", "partitions": [], "cutoff_yyyymm": "bad"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 5
    payload = json.dumps({"table_rows": 10_000_000, "has_timestamp_key": True})
    assert main(["--tool", "recommend_partition_strategy", "--args", payload]) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert invoked["result"]["strategy"] == "RANGE"
    assert main(["--tool", "recommend_partition_strategy", "--args", "{oops"]) == 1
