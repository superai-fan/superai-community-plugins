"""Tests for tool-call-repair plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import tool_call_repair as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-tool-call-repair"
    assert manifest["slug"] == "tool-call-repair"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/tool-call-repair"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_repair_json_fences_prose_and_syntax() -> None:
    raw = (
        "Sure, here is the payload:\n"
        "```json\n"
        "{\n"
        "  // inline comment\n"
        "  query: 'weather in Tokyo',\n"
        "  days: 3,\n"
        "  exact: True,\n"
        "  cursor: None,\n"
        "}\n"
        "```\n"
        "Hope that helps!"
    )
    res = mod.repair_json(raw)
    assert res["valid"] is True
    assert res["parsed"] == {"query": "weather in Tokyo", "days": 3, "exact": True, "cursor": None}
    rules = {entry["rule"] for entry in res["repair_log"]}
    assert "strip_markdown_fence" in rules
    assert "strip_comments" in rules
    assert "quote_unquoted_keys" in rules
    assert "single_to_double_quotes" in rules
    assert "normalize_literals" in rules
    assert "remove_trailing_commas" in rules


def test_repair_json_unbalanced_braces_and_raw_newline() -> None:
    raw = '{"items": [{"title": "line1\nline2", "score": 9}'
    res = mod.repair_json(raw)
    assert res["valid"] is True
    assert res["parsed"] == {"items": [{"title": "line1\nline2", "score": 9}]}
    rules = {entry["rule"] for entry in res["repair_log"]}
    assert "escape_control_chars" in rules
    assert "balance_delimiters" in rules


def test_repair_json_unterminated_string_and_extra_closer() -> None:
    raw = '{"msg": "hello}}'
    res = mod.repair_json(raw)
    assert res["valid"] is True
    assert res["parsed"]["msg"] == "hello}}"
    # Also test extra closing bracket outside strings
    res2 = mod.repair_json('{"a": [1, 2]]}')
    assert res2["valid"] is True
    assert res2["parsed"] == {"a": [1, 2]}
    assert any(r["rule"] == "drop_extra_closers" for r in res2["repair_log"])


def test_coerce_to_schema_strings_and_defaults() -> None:
    schema = {
        "type": "object",
        "properties": {
            "limit": {"type": "integer", "minimum": 1, "maximum": 100},
            "ratio": {"type": "number"},
            "enabled": {"type": "boolean"},
            "tags": {"type": "array", "items": {"type": "string"}},
            "mode": {"type": "string", "default": "fast", "enum": ["fast", "deep"]},
        },
        "required": ["limit", "enabled"],
    }
    raw_value = {
        "limit": "25",
        "ratio": "0.75",
        "enabled": "yes",
        "tags": '["a", "b"]',
    }
    res = mod.coerce_to_schema(raw_value, schema)
    assert res["valid"] is True
    assert res["coerced"] == {
        "limit": 25,
        "ratio": 0.75,
        "enabled": True,
        "tags": ["a", "b"],
        "mode": "fast",
    }
    assert len(res["changes"]) == 5


def test_validate_tool_args_reports_all_error_codes() -> None:
    schema = {
        "type": "object",
        "properties": {
            "name": {"type": "string", "minLength": 3, "pattern": r"^[a-z]+$"},
            "count": {"type": "integer", "minimum": 1, "maximum": 10},
            "kind": {"type": "string", "enum": ["a", "b"]},
        },
        "required": ["name", "count"],
        "additionalProperties": False,
    }
    res = mod.validate_tool_args({"name": "A1", "count": 99, "kind": "c", "extra": 1}, schema)
    assert res["valid"] is False
    codes = {e["code"] for e in res["errors"]}
    assert {"length_violation", "pattern_mismatch", "range_violation", "enum_violation", "unexpected_property"} <= codes


def test_repair_tool_call_string_and_dict() -> None:
    schema = {
        "type": "object",
        "properties": {
            "page": {"type": "integer"},
            "verbose": {"type": "boolean"},
        },
        "required": ["page"],
    }
    res_str = mod.repair_tool_call("fetch_page", "```json\n{page: '3', verbose: 'false',}\n```", schema=schema)
    assert res_str["valid"] is True
    assert res_str["repaired_arguments"] == {"page": 3, "verbose": False}
    assert res_str["tool_name"] == "fetch_page"

    res_dict = mod.repair_tool_call("fetch_page", {"page": "4", "verbose": 1}, schema=schema)
    assert res_dict["valid"] is True
    assert res_dict["repaired_arguments"] == {"page": 4, "verbose": True}


def test_batch_repair_calls_summary() -> None:
    calls = [
        {"id": "c1", "name": "sum", "arguments": "{'a': '2', 'b': '3',}"},
        {"id": "c2", "name": "ping", "arguments": "{ok: True,}"},
        {"id": "c3", "name": "broken", "arguments": "not-json-at-all"},
    ]
    res = mod.batch_repair_calls(calls)
    assert res["total"] == 3
    assert res["repaired_ok"] == 2
    assert res["failed"] == 1
    assert res["total_fixes"] > 0
    assert "quote_unquoted_keys" in res["fix_breakdown"]


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("repair_json", {"raw": '{"x": 1}'})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "repair_json"
    assert ok["result"]["parsed"] == {"x": 1}

    assert mod.handle_tool("unknown_tool", {})["ok"] is False
    assert mod.handle_tool("repair_json", {})["ok"] is False
    assert mod.handle_tool("repair_json", {"raw": 123})["ok"] is False
    assert mod.handle_tool("repair_tool_call", {"name": "", "arguments": "{}"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    rc = mod.main(["--tool", "repair_json", "--args", json.dumps({"raw": "{k: 'v',}"})])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["result"]["parsed"] == {"k": "v"}

    rc_bad = mod.main(["--tool", "repair_json", "--args", "{invalid"])
    assert rc_bad == 2
