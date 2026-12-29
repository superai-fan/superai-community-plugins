"""Tests for sql-seed-generator plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import sql_seed_generator as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

_SCHEMA = """
CREATE TABLE orders (
    id INT PRIMARY KEY,
    user_id INT NOT NULL,
    status VARCHAR(20) CHECK (status IN ('open', 'paid', 'closed')),
    total DECIMAL(10, 2) NOT NULL,
    note VARCHAR(50),
    FOREIGN KEY (user_id) REFERENCES users(id)
);
CREATE TABLE users (
    id INT PRIMARY KEY,
    email VARCHAR(120) UNIQUE NOT NULL,
    active BOOLEAN NOT NULL
);
"""


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-sql-seed-generator"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_parse_ddl_extracts_constraints() -> None:
    out = mod.handle_tool("parse_ddl", {"ddl": _SCHEMA})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["table_count"] == 2
    orders = next(t for t in out["result"]["tables"] if t["name"] == "orders")
    assert orders["foreign_keys"][0]["ref_table"] == "users"
    status_col = next(c for c in orders["columns"] if c["name"] == "status")
    assert status_col["enum_values"] == ["open", "paid", "closed"]


def test_order_tables_parent_first_and_cycle_detection() -> None:
    out = mod.handle_tool("order_tables", {"ddl": _SCHEMA})
    assert out["ok"] is True
    assert out["result"]["has_fk_cycle"] is False
    assert out["result"]["insert_order"] == ["users", "orders"]

    cyclic = (
        "CREATE TABLE a (id INT PRIMARY KEY, b_id INT REFERENCES b(id));"
        "CREATE TABLE b (id INT PRIMARY KEY, a_id INT REFERENCES a(id));"
    )
    cyc_out = mod.handle_tool("order_tables", {"ddl": cyclic})
    assert cyc_out["ok"] is True
    assert cyc_out["result"]["has_fk_cycle"] is True
    assert cyc_out["result"]["blocked_tables"] == ["a", "b"]


def test_generate_inserts_is_deterministic_and_fk_valid() -> None:
    out1 = mod.handle_tool("generate_inserts", {"ddl": _SCHEMA, "rows_per_table": 3, "seed": 99})
    out2 = mod.handle_tool("generate_inserts", {"ddl": _SCHEMA, "rows_per_table": 3, "seed": 99})
    assert out1["ok"] is True
    assert out1["result"]["sql"] == out2["result"]["sql"]
    assert out1["result"]["statement_count"] == 6
    assert out1["result"]["statements"][0].startswith("INSERT INTO users")
    assert out1["result"]["statements"][3].startswith("INSERT INTO orders")
    assert "@example.test" in out1["result"]["sql"]


def test_generate_json_fixtures_and_fk_match() -> None:
    out = mod.handle_tool("generate_json_fixtures", {"ddl": _SCHEMA, "rows_per_table": 2, "seed": 7})
    assert out["ok"] is True
    user_ids = {r["id"] for r in out["result"]["fixtures"]["users"]}
    for order in out["result"]["fixtures"]["orders"]:
        assert order["user_id"] in user_ids
        assert order["status"] in ("open", "paid", "closed")


def test_generate_boundary_cases() -> None:
    out = mod.handle_tool("generate_boundary_cases", {"ddl": _SCHEMA})
    assert out["ok"] is True
    order_cases = out["result"]["boundary_cases"]["orders"]
    assert order_cases[0]["note"] is None
    assert order_cases[0]["status"] == "open"
    assert order_cases[1]["status"] == "closed"
    assert len(order_cases[1]["note"]) == 50


def test_error_handling_invalid_inputs() -> None:
    assert mod.handle_tool("parse_ddl", {"ddl": "SELECT 1;"})["ok"] is False
    assert mod.handle_tool("generate_inserts", {"ddl": _SCHEMA, "rows_per_table": 0})["ok"] is False
    assert mod.handle_tool("generate_inserts", {"ddl": "CREATE TABLE x (id INT"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    args = json.dumps({"ddl": "CREATE TABLE t (id INT PRIMARY KEY, name VARCHAR(20));", "rows_per_table": 2})
    assert mod.main(["--tool", "generate_inserts", "--args", args]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["statement_count"] == 2
