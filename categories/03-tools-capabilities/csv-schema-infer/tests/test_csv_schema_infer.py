"""Tests for csv-schema-infer plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import csv_schema_infer as mod

SAMPLE = (
    "id,email,role,active,joined,score\n"
    "1,ada@example.com,admin,true,2026-01-10,95.5\n"
    "2,lin@example.com,user,false,2026-02-12,88.0\n"
    "3,bob@example.com,user,true,2026-03-01,91.0\n"
    "4,eve@example.com,admin,true,2026-04-05,\n"
)


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-csv-schema-infer"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_sniff_dialect_semicolon_and_comma() -> None:
    s1 = mod.sniff_dialect(SAMPLE)
    assert s1["delimiter"] == ","
    assert s1["consistent_widths"] is True

    s2 = mod.sniff_dialect("a;b;c\n1;2;3\n4;5;6\n")
    assert s2["delimiter"] == ";"


def test_infer_schema_semantic_types() -> None:
    schema = mod.infer_schema(SAMPLE)
    by_name = {c["name"]: c for c in schema["columns"]}
    assert by_name["id"]["type"] == "integer"
    assert by_name["email"]["type"] == "email"
    assert by_name["role"]["type"] == "enum"
    assert by_name["active"]["type"] == "boolean"
    assert by_name["joined"]["type"] == "date"
    assert by_name["score"]["type"] == "float"
    assert by_name["score"]["nullable"] is True
    assert "id" in schema["candidate_primary_keys"]


def test_find_dirty_rows_flags_ragged_dup_and_mismatch() -> None:
    dirty = (
        "id,score\n"
        "1,10\n"
        "2,20\n"
        "3,30\n"
        "4,40\n"
        "5,50\n"
        "6,60\n"
        "7,not_a_num\n"
        "1,10\n"
        "9\n"
    )
    res = mod.find_dirty_rows(dirty)
    kinds = {i["kind"] for i in res["issues"]}
    assert "type_mismatch" in kinds
    assert "duplicate_row" in kinds
    assert "ragged_row" in kinds


def test_emit_json_schema() -> None:
    res = mod.emit_json_schema(SAMPLE, title="UserRow")
    js = res["json_schema"]
    assert js["title"] == "UserRow"
    assert js["properties"]["email"]["format"] == "email"
    assert js["properties"]["score"]["type"] == ["number", "null"]
    assert "id" in js["required"]


def test_emit_sql_ddl_dialects() -> None:
    pg = mod.emit_sql_ddl(SAMPLE, table_name="users", dialect="postgres")
    assert 'CREATE TABLE "users"' in pg["ddl"]
    assert "BIGINT NOT NULL PRIMARY KEY" in pg["ddl"]
    assert "DOUBLE PRECISION" in pg["ddl"]

    my = mod.emit_sql_ddl(SAMPLE, table_name="users", dialect="mysql")
    assert "CREATE TABLE `users`" in my["ddl"]

    sq = mod.emit_sql_ddl(SAMPLE, table_name="users", dialect="sqlite")
    assert "INTEGER NOT NULL PRIMARY KEY" in sq["ddl"]


def test_error_handling_and_envelope() -> None:
    assert mod.handle_tool("sniff_dialect", {"csv_text": "   "})["ok"] is False
    assert mod.handle_tool("emit_sql_ddl", {"csv_text": SAMPLE, "dialect": "oracle"})["ok"] is False
    assert mod.handle_tool("emit_sql_ddl", {"csv_text": SAMPLE, "table_name": "bad-name!"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    ok = mod.handle_tool("infer_schema", {"csv_text": "a,b\n1,x\n"})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "infer_schema"


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"csv_text": "id,ok\n1,true\n2,false\n"})
    assert mod.main(["--tool", "infer_schema", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["column_count"] == 2
