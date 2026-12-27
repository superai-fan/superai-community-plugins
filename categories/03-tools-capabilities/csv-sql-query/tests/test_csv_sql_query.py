"""Tests for csv-sql-query plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import csv_sql_query as mod

SALES_CSV = (
    "id,dept,rep,amount\n"
    "1,eng,Ada,120.5\n"
    "2,eng,Lin,139.5\n"
    "3,sales,Bob,90.0\n"
    "4,sales,Eve,\n"
)


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-csv-sql-query"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_query_csv_group_by_and_window() -> None:
    sql = (
        "SELECT dept, COUNT(*) AS cnt, ROUND(SUM(amount), 2) AS total "
        "FROM data GROUP BY dept ORDER BY total DESC"
    )
    res = mod.query_csv(sql=sql, csv_text=SALES_CSV)
    assert res["row_count"] == 2
    assert res["records"][0] == {"dept": "eng", "cnt": 2, "total": 260.0}

    win = mod.query_csv(
        sql="SELECT rep, amount, RANK() OVER (ORDER BY amount DESC) AS rnk FROM data WHERE amount IS NOT NULL",
        csv_text=SALES_CSV,
    )
    assert win["records"][0]["rep"] == "Lin" and win["records"][0]["rnk"] == 1


def test_query_tsv_auto_delimiter_and_markdown_output() -> None:
    tsv = "name\tscore\nAda\t95\nLin\t88\n"
    res = mod.query_csv(sql="SELECT * FROM data ORDER BY score DESC", csv_text=tsv, output_format="markdown")
    assert res["tables"]["data"]["delimiter"] == "\t"
    assert "| Ada | 95 |" in res["formatted"]


def test_check_sql_safety_blocks_dangerous_statements() -> None:
    assert mod.check_sql_safety("SELECT 1")["safe"] is True
    assert mod.check_sql_safety("WITH c AS (SELECT 1 AS x) SELECT * FROM c")["safe"] is True
    assert mod.check_sql_safety("DROP TABLE data")["safe"] is False
    assert mod.check_sql_safety("DELETE FROM data")["safe"] is False
    assert mod.check_sql_safety("PRAGMA table_info(data)")["safe"] is False
    assert mod.check_sql_safety("ATTACH DATABASE ':memory:' AS extra")["safe"] is False
    assert mod.check_sql_safety("SELECT 1; DROP TABLE data")["safe"] is False
    # Write keywords inside string literals should not falsely trigger block
    assert mod.check_sql_safety("SELECT 'DROP TABLE x' AS note FROM data")["safe"] is True


def test_query_csv_rejects_write_query() -> None:
    out = mod.handle_tool("query_csv", {"csv_text": SALES_CSV, "sql": "DELETE FROM data"})
    assert out["ok"] is False
    assert "read-only" in out["error"]


def test_profile_table_stats_and_types() -> None:
    prof = mod.profile_table(SALES_CSV, top_k=2)
    assert prof["row_count"] == 4
    col_map = {c["column"]: c for c in prof["columns"]}
    assert col_map["id"]["inferred_type"] == "INTEGER"
    assert col_map["amount"]["inferred_type"] == "REAL"
    assert col_map["amount"]["null_count"] == 1
    assert col_map["amount"]["min"] == 90.0
    assert col_map["amount"]["max"] == 139.5


def test_convert_tabular_formats() -> None:
    as_json = mod.convert_tabular(SALES_CSV, output_format="json", limit=2)
    assert len(json.loads(as_json["formatted"])) == 2

    as_tsv = mod.convert_tabular(SALES_CSV, output_format="tsv", limit=1)
    assert "id\tdept\trep\tamount" in as_tsv["formatted"]


def test_join_tables_inner_and_left() -> None:
    users = "uid,name\n1,Ada\n2,Lin\n3,Bob\n"
    orders = "uid,item\n1,book\n1,pen\n2,laptop\n"
    inner = mod.join_tables(users, orders, on="uid", join_type="inner")
    assert inner["row_count"] == 3
    left = mod.join_tables(users, orders, on="uid", join_type="left")
    assert left["row_count"] == 4


def test_error_handling_and_envelope() -> None:
    assert mod.handle_tool("query_csv", {"sql": "SELECT 1"})["ok"] is False
    assert mod.handle_tool("convert_tabular", {"csv_text": SALES_CSV, "output_format": "parquet"})["ok"] is False
    assert mod.handle_tool("join_tables", {"left_csv": SALES_CSV, "right_csv": SALES_CSV, "join_type": "inner"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    ok = mod.handle_tool("check_sql_safety", {"sql": "SELECT * FROM data"})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "check_sql_safety"


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"csv_text": "k,v\na,1\nb,2\n", "sql": "SELECT SUM(v) AS total FROM data"})
    assert mod.main(["--tool", "query_csv", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["records"][0]["total"] == 3
