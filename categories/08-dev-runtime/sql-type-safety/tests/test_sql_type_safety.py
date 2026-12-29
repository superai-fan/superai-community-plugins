"""Tests for superai-sql-type-safety."""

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
    assert data["id"] == PLUGIN_ID == "superai-sql-type-safety"
    assert data["slug"] == "sql-type-safety"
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


def test_lint_schema_types_detects_ts001_to_ts006() -> None:
    ddl = (
        "CREATE TABLE invoices ("
        "id INT PRIMARY KEY, "
        "customer_id INT, "
        "total_amount FLOAT NOT NULL, "
        "created_at TIMESTAMP NOT NULL, "
        "contact_email VARCHAR(64), "
        "region_code CHAR(16)"
        ");"
    )
    res = handle_tool("lint_schema_types", {"ddl": ddl})
    assert res["ok"] is True
    assert res["plugin_id"] == PLUGIN_ID
    rules = set(res["result"]["by_rule"].keys())
    assert {"TS001", "TS002", "TS003", "TS004", "TS005", "TS006"}.issubset(rules)


def test_lint_schema_types_clean_schema() -> None:
    ddl = (
        "CREATE TABLE ledger ("
        "id BIGINT PRIMARY KEY, "
        "account_id BIGINT NOT NULL, "
        "amount NUMERIC(18, 4) NOT NULL, "
        "created_at TIMESTAMPTZ NOT NULL, "
        "email VARCHAR(255) NOT NULL"
        ");"
    )
    res = handle_tool("lint_schema_types", {"ddl": ddl})
    assert res["ok"] is True
    assert res["result"]["finding_count"] == 0
    assert res["result"]["score"] == 100


def test_check_join_type_safety() -> None:
    ddl = (
        "CREATE TABLE users (id BIGINT PRIMARY KEY, code VARCHAR(32)); "
        "CREATE TABLE orders (id BIGINT PRIMARY KEY, user_id INT NOT NULL, ref_code INT);"
    )
    queries = [
        "SELECT * FROM users u JOIN orders o ON u.id = o.user_id",
        "SELECT * FROM users u JOIN orders o ON u.code = o.ref_code",
        "SELECT * FROM users u JOIN orders o ON u.id = o.id",
    ]
    res = handle_tool("check_join_type_safety", {"ddl": ddl, "queries": queries})
    assert res["ok"] is True
    assert res["result"]["mismatch_count"] == 2
    assert res["result"]["mismatches"][0]["severity"] == "medium"
    assert res["result"]["mismatches"][1]["severity"] == "high"


def test_extract_column_catalog() -> None:
    ddl = "CREATE TABLE items (id BIGINT PRIMARY KEY, sku VARCHAR(64) NOT NULL);"
    res = handle_tool("extract_column_catalog", {"ddl": ddl})
    assert res["ok"] is True
    assert res["result"]["table_count"] == 1
    assert len(res["result"]["tables"]["items"]) == 2
    assert res["result"]["tables"]["items"][0]["is_primary_key"] is True


def test_suggest_type_upgrades() -> None:
    ddl = "CREATE TABLE payments (id INT PRIMARY KEY, fee DOUBLE NOT NULL);"
    res = handle_tool("suggest_type_upgrades", {"ddl": ddl})
    assert res["ok"] is True
    assert "NUMERIC(18, 4)" in res["result"]["alter_sql"]
    assert "BIGINT" in res["result"]["alter_sql"]


def test_score_schema_precision() -> None:
    clean = "CREATE TABLE ok (id BIGINT PRIMARY KEY, price NUMERIC(10, 2) NOT NULL);"
    r1 = handle_tool("score_schema_precision", {"ddl": clean})
    assert r1["ok"] is True
    assert r1["result"]["grade"] == "A"

    dirty = "CREATE TABLE bad (id INT PRIMARY KEY, price FLOAT, cost DOUBLE, amount REAL, created_at TIMESTAMP);"
    r2 = handle_tool("score_schema_precision", {"ddl": dirty})
    assert r2["ok"] is True
    assert r2["result"]["grade"] == "D"


def test_error_handling() -> None:
    assert handle_tool("bad_tool", {})["ok"] is False
    assert handle_tool("lint_schema_types", {"ddl": 42})["ok"] is False
    assert handle_tool("check_join_type_safety", {"ddl": "CREATE TABLE t (id INT);", "queries": []})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 5
    payload = json.dumps({"ddl": "CREATE TABLE t (id BIGINT PRIMARY KEY, amount NUMERIC(12, 2));"})
    assert main(["--tool", "lint_schema_types", "--args", payload]) == 0
    invoked = json.loads(capsys.readouterr().out)
    assert invoked["ok"] is True
    assert invoked["result"]["score"] == 100
    assert main(["--tool", "lint_schema_types", "--args", "{oops"]) == 1
