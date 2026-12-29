"""Tests for sql-explain-coach plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import sql_explain_coach as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-sql-explain-coach"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_parse_postgres_text_and_diagnose() -> None:
    plan = (
        "Sort  (cost=4500.00..4620.00 rows=48000 width=64) (actual time=120.1..145.2 rows=120 loops=1)\n"
        "  Sort Key: created_at\n"
        "  Sort Method: external merge  Disk: 2048kB\n"
        "  ->  Seq Scan on orders  (cost=0.00..3100.00 rows=48000 width=64) (actual time=0.2..95.4 rows=120 loops=1)\n"
        "        Filter: (tenant_id = 7 AND status = 'paid' AND created_at >= '2026-01-01')\n"
        "        Rows Removed by Filter: 47880\n"
    )
    out = mod.handle_tool("diagnose_plan", {"plan_text": plan})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    codes = {f["code"] for f in out["result"]["findings"]}
    assert {"QP001", "QP003", "QP004", "QP005"}.issubset(codes)
    assert out["result"]["score"] < 60


def test_parse_postgres_json_plan() -> None:
    payload = json.dumps([
        {
            "Plan": {
                "Node Type": "Nested Loop",
                "Total Cost": 2200.5,
                "Plan Rows": 5000,
                "Plans": [
                    {"Node Type": "Seq Scan", "Relation Name": "users", "Total Cost": 1800.0, "Plan Rows": 5000},
                ],
            }
        }
    ])
    out = mod.handle_tool("parse_plan", {"plan_text": payload})
    assert out["ok"] is True
    assert out["result"]["dialect"] == "postgres"
    assert out["result"]["node_count"] == 2
    assert out["result"]["tables"] == ["users"]


def test_parse_mysql_explain_table() -> None:
    mysql = (
        "+----+-------------+--------+------+---------------+------+---------+------+--------+--------------------------------+\n"
        "| id | select_type | table  | type | possible_keys | key  | key_len | ref  | rows   | Extra                          |\n"
        "+----+-------------+--------+------+---------------+------+---------+------+--------+--------------------------------+\n"
        "|  1 | SIMPLE      | events | ALL  | NULL          | NULL | NULL    | NULL | 120000 | Using temporary; Using filesort |\n"
        "+----+-------------+--------+------+---------------+------+---------+------+--------+--------------------------------+\n"
    )
    out = mod.handle_tool("diagnose_plan", {"plan_text": mysql})
    assert out["ok"] is True
    assert out["result"]["dialect"] == "mysql"
    codes = {f["code"] for f in out["result"]["findings"]}
    assert {"QP001", "QP003", "QP007"}.issubset(codes)


def test_parse_sqlite_query_plan() -> None:
    sqlite_plan = (
        "0|0|0|SCAN TABLE orders\n"
        "0|0|0|USE TEMP B-TREE FOR ORDER BY\n"
    )
    out = mod.handle_tool("diagnose_plan", {"plan_text": sqlite_plan})
    assert out["ok"] is True
    assert out["result"]["dialect"] == "sqlite"
    codes = {f["code"] for f in out["result"]["findings"]}
    assert {"QP001", "QP003"}.issubset(codes)


def test_recommend_indexes_esr_order() -> None:
    plan = "Seq Scan on orders  (cost=0.00..2500.00 rows=50000 width=64)\n  Filter: (tenant_id = 42 AND created_at >= '2026-01-01')\n"
    sql = "SELECT id FROM orders WHERE tenant_id = 42 AND status = 'open' AND created_at >= '2026-01-01' ORDER BY updated_at DESC LIMIT 20"
    out = mod.handle_tool("recommend_indexes", {"plan_text": plan, "query_sql": sql, "dialect": "postgres"})
    assert out["ok"] is True
    rec = out["result"]["recommendations"][0]
    assert rec["table"] == "orders"
    assert rec["columns"][0] == "tenant_id"
    assert "CREATE INDEX CONCURRENTLY" in rec["ddl"]
    assert rec["esr_breakdown"]["sort"] == ["updated_at"]
    assert "created_at" in rec["esr_breakdown"]["range"]


def test_compare_plans_improved() -> None:
    before = "Seq Scan on orders  (cost=0.00..5000.00 rows=90000 width=64)"
    after = "Index Scan using idx_orders on orders  (cost=0.42..12.50 rows=5 width=64)"
    out = mod.handle_tool("compare_plans", {"before_plan": before, "after_plan": after})
    assert out["ok"] is True
    assert out["result"]["verdict"] == "improved"
    assert out["result"]["cost_delta_pct"] < -90
    assert "QP001" in out["result"]["resolved_codes"]


def test_explain_finding_and_errors() -> None:
    all_rules = mod.handle_tool("explain_finding", {})
    assert all_rules["ok"] is True
    assert all_rules["result"]["count"] == 7
    assert mod.handle_tool("explain_finding", {"code": "qp003"})["ok"] is True
    assert mod.handle_tool("explain_finding", {"code": "QP999"})["ok"] is False
    assert mod.handle_tool("parse_plan", {"plan_text": "   "})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    args = json.dumps({"plan_text": "SCAN orders\n"})
    assert mod.main(["--tool", "parse_plan", "--args", args]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["dialect"] == "sqlite"
