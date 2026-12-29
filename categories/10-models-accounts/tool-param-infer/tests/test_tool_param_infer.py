"""Tests for superai-tool-param-infer."""

from __future__ import annotations

import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

ROOT = Path(__file__).resolve().parent.parent

SCHEMA = {
    "type": "object",
    "required": ["date", "format", "email"],
    "properties": {
        "date": {"type": "string", "format": "date"},
        "format": {"type": "string", "enum": ["json", "csv", "parquet"]},
        "email": {"type": "string", "format": "email"},
        "limit": {"type": "integer", "minimum": 1, "maximum": 100},
        "include_header": {"type": "boolean"},
        "query": {"type": "string"},
    },
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-tool-param-infer"
    assert manifest["slug"] == "tool-param-infer"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/tool-param-infer"
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10 and len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert 12 <= len(manifest["summary_en"]) <= 280
    assert 8 <= len(manifest["summary_zh"]) <= 200
    assert len(TOOL_SPEC) == 4


def test_extract_slots_entities() -> None:
    res = handle_tool(
        "extract_slots",
        {"text": 'Send "weekly report" for 2026-12-26 to ops@example.com from https://api.example.com/v1 limit=25'},
    )
    assert res["ok"] is True
    body = res["result"]
    assert body["dates"] == ["2026-12-26"]
    assert body["emails"] == ["ops@example.com"]
    assert body["urls"] == ["https://api.example.com/v1"]
    assert body["quoted"] == ["weekly report"]
    assert body["kv_pairs"]["limit"] == "25"


def test_infer_tool_args_happy_path() -> None:
    res = handle_tool(
        "infer_tool_args",
        {
            "text": 'Export csv on 2026-12-26 to owner@example.com limit=20 query="active users" include_header=true',
            "input_schema": SCHEMA,
        },
    )
    assert res["ok"] is True
    body = res["result"]
    assert body["ready_to_call"] is True
    assert body["args"]["date"] == "2026-12-26"
    assert body["args"]["format"] == "csv"
    assert body["args"]["email"] == "owner@example.com"
    assert body["args"]["limit"] == 20
    assert body["args"]["include_header"] is True
    assert body["args"]["query"] == "active users"


def test_validate_inferred_args_valid_and_invalid() -> None:
    ok_res = handle_tool(
        "validate_inferred_args",
        {"args": {"date": "2026-12-26", "format": "json", "email": "a@example.com", "limit": 50}, "input_schema": SCHEMA},
    )
    assert ok_res["ok"] is True and ok_res["result"]["valid"] is True

    bad_res = handle_tool(
        "validate_inferred_args",
        {"args": {"format": "xml", "limit": 500}, "input_schema": SCHEMA},
    )
    assert bad_res["ok"] is True
    assert bad_res["result"]["valid"] is False
    assert bad_res["result"]["error_count"] == 4


def test_suggest_clarification_missing_and_low_conf() -> None:
    res = handle_tool(
        "suggest_clarification",
        {"text": "Please include 10 items on 2026-12-26", "input_schema": SCHEMA, "min_confidence": 0.6},
    )
    assert res["ok"] is True
    body = res["result"]
    assert body["needs_clarification"] is True
    fields = {q["field"] for q in body["questions"]}
    assert "format" in fields and "email" in fields


def test_enum_case_insensitive_kv_coercion() -> None:
    res = handle_tool(
        "infer_tool_args",
        {"text": "format=PARQUET date=2026-12-01 email=dev@example.com", "input_schema": SCHEMA},
    )
    assert res["ok"] is True
    assert res["result"]["args"]["format"] == "parquet"
    assert res["result"]["confidences"]["format"] >= 0.9


def test_error_handling() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("extract_slots", {"text": 999})["ok"] is False
    assert handle_tool("infer_tool_args", {"text": "hi", "input_schema": SCHEMA, "min_confidence": 1.5})["ok"] is False
    assert handle_tool("validate_inferred_args", {"args": "bad", "input_schema": SCHEMA})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "extract_slots", "--args", json.dumps({"text": "Meet 2026-12-26 contact dev@example.com"})])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["dates"] == ["2026-12-26"]
    assert main(["--tool", "extract_slots", "--args", "{bad"]) == 1
