"""Tests for sql-ddl-diff-kit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import sql_ddl_diff_kit as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-sql-ddl-diff-kit"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert len(manifest["intent_tags"]) == len({t.lower() for t in manifest["intent_tags"]})


def test_diff_ddl_detects_destructive_and_additive() -> None:
    v1 = (
        "CREATE TABLE users (id INT PRIMARY KEY, name VARCHAR(40), legacy TEXT);\n"
        "CREATE TABLE temp_old (id INT PRIMARY KEY);\n"
        "CREATE INDEX idx_users_name ON users (name);\n"
    )
    v2 = (
        "CREATE TABLE users (id INT PRIMARY KEY, name VARCHAR(80) NOT NULL, email TEXT NOT NULL);\n"
        "CREATE TABLE profiles (id INT PRIMARY KEY);\n"
        "CREATE INDEX idx_users_email ON users (email);\n"
    )
    out = mod.handle_tool("diff_ddl", {"old_ddl": v1, "new_ddl": v2})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    kinds = {c["kind"] for c in out["result"]["changes"]}
    assert {"table_dropped", "table_added", "column_dropped", "column_added", "type_changed", "nullability_tightened", "index_dropped", "index_added"}.issubset(kinds)
    assert out["result"]["risk_level"] == "critical"


def test_safe_additive_change_is_low_risk() -> None:
    v1 = "CREATE TABLE items (id INT PRIMARY KEY);"
    v2 = "CREATE TABLE items (id INT PRIMARY KEY, note TEXT);"
    chk = mod.handle_tool("check_destructive", {"old_ddl": v1, "new_ddl": v2})
    assert chk["ok"] is True
    assert chk["result"]["safe"] is True
    assert chk["result"]["risk_level"] == "low"


def test_draft_migration_emits_expand_sql_and_warnings() -> None:
    v1 = "CREATE TABLE orders (id INT PRIMARY KEY, old_col INT);"
    v2 = "CREATE TABLE orders (id INT PRIMARY KEY, code TEXT);\nCREATE INDEX idx_orders_code ON orders (code);"
    out = mod.handle_tool("draft_migration", {"old_ddl": v1, "new_ddl": v2})
    assert out["ok"] is True
    sql = out["result"]["migration_sql"]
    assert "ALTER TABLE orders ADD COLUMN code TEXT;" in sql
    assert "CREATE INDEX CONCURRENTLY idx_orders_code" in sql
    assert "DESTRUCTIVE" in sql
    assert out["result"]["warning_count"] == 1


def test_parse_snapshot_and_risk_summary() -> None:
    ddl = "CREATE TABLE t (id INT PRIMARY KEY, val INT DEFAULT 0);\nCREATE INDEX idx_t_val ON t (val);"
    snap = mod.handle_tool("parse_snapshot", {"ddl": ddl})
    assert snap["ok"] is True
    assert snap["result"]["table_count"] == 1
    assert snap["result"]["index_count"] == 1

    summ = mod.handle_tool("summarize_risk", {"old_ddl": ddl, "new_ddl": ddl})
    assert summ["ok"] is True
    assert summ["result"]["change_count"] == 0


def test_error_handling_invalid_inputs() -> None:
    assert mod.handle_tool("parse_snapshot", {"ddl": ""})["ok"] is False
    assert mod.handle_tool("parse_snapshot", {"ddl": "CREATE TABLE x (id INT"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    args = json.dumps({"old_ddl": "CREATE TABLE a (id INT PRIMARY KEY);", "new_ddl": "CREATE TABLE a (id INT PRIMARY KEY, x INT);"})
    assert mod.main(["--tool", "summarize_risk", "--args", args]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["destructive_count"] == 0


def test_relaxed_nullability_is_non_destructive() -> None:
    v1 = "CREATE TABLE users (id INT PRIMARY KEY, nick TEXT NOT NULL);"
    v2 = "CREATE TABLE users (id INT PRIMARY KEY, nick TEXT);"
    assert mod.check_destructive(v1, v2)["safe"] is True
