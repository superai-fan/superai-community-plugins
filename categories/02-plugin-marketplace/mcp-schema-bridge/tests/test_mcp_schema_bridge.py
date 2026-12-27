"""Tests for mcp-schema-bridge plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import mcp_schema_bridge as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def _sample_mcp_tool() -> dict:
    return {
        "name": "search_plugins",
        "description": "Search plugin catalog.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "minLength": 2},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50},
                "mode": {"type": "string", "enum": ["local", "cloud"]},
                "filters": {
                    "type": "object",
                    "properties": {"tags": {"type": "array", "items": {"type": "string"}}},
                },
            },
            "required": ["query"],
        },
    }


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-mcp-schema-bridge"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_convert_roundtrip_all_formats() -> None:
    mcp_tool = _sample_mcp_tool()
    oa = mod.convert_tool_schema(mcp_tool, "openai", strict=True)
    assert oa["source_format"] == "mcp"
    assert oa["converted"]["type"] == "function"
    assert oa["converted"]["function"]["strict"] is True
    assert oa["converted"]["function"]["parameters"]["additionalProperties"] is False
    assert set(oa["converted"]["function"]["parameters"]["required"]) == {"query", "limit", "mode", "filters"}

    anth = mod.convert_tool_schema(oa["converted"], "anthropic")
    assert anth["source_format"] == "openai"
    assert "input_schema" in anth["converted"]

    dsh = mod.convert_tool_schema(anth["converted"], "dsh", plugin_id="superai-demo")
    assert dsh["source_format"] == "anthropic"
    assert dsh["converted"]["plugin_id"] == "superai-demo"
    assert "parameters" in dsh["converted"]

    back = mod.convert_tool_schema(dsh["converted"], "mcp")
    assert back["converted"]["name"] == "search_plugins"
    assert "inputSchema" in back["converted"]


def test_convert_batch_with_error_isolation() -> None:
    res = mod.convert_batch_schemas([_sample_mcp_tool(), {"bad": True}], "anthropic")
    assert res["total"] == 2
    assert res["succeeded"] == 1
    assert res["failed"] == 1
    assert res["converted"][0]["name"] == "search_plugins"
    assert res["errors"][0]["index"] == 1


def test_validate_json_schema_structure_errors() -> None:
    bad_schema = {
        "type": "object",
        "properties": {
            "count": {"type": "integer", "minimum": 10, "maximum": 5},
            "status": {"type": "string", "enum": ["ok", "ok", 123]},
        },
        "required": ["missing_prop"],
    }
    res = mod.validate_json_schema(bad_schema)
    assert res["valid"] is False
    assert res["schema_valid"] is False
    assert any("missing_prop" in e for e in res["errors"])
    assert any("minimum" in e for e in res["errors"])
    assert any("duplicate" in e for e in res["errors"])
    assert any("123" in e for e in res["errors"])


def test_validate_json_schema_payload_checks() -> None:
    schema = _sample_mcp_tool()["inputSchema"]
    good = mod.validate_json_schema(schema, {"query": "mcp", "limit": 5, "mode": "local"}, _has_payload=True)
    assert good["valid"] is True
    assert good["payload_valid"] is True

    bad = mod.validate_json_schema(schema, {"query": "a", "limit": 100, "mode": "bad"}, _has_payload=True)
    assert bad["valid"] is False
    assert bad["payload_valid"] is False
    assert len(bad["payload_errors"]) == 3


def test_diff_tool_schemas_breaking_and_non_breaking() -> None:
    old = _sample_mcp_tool()
    new = json.loads(json.dumps(old))
    new["inputSchema"]["properties"].pop("filters")
    new["inputSchema"]["required"].append("limit")
    new["inputSchema"]["properties"]["mode"]["enum"] = ["local"]
    new["inputSchema"]["properties"]["note"] = {"type": "string"}
    res = mod.diff_tool_schemas(old, new)
    assert res["has_breaking_changes"] is True
    kinds = {c["kind"] for c in res["changes"]}
    assert "property_removed" in kinds
    assert "required_added" in kinds
    assert "enum_values_removed" in kinds
    assert "property_added" in kinds
    assert res["non_breaking_count"] >= 1


def test_diff_tool_schemas_non_breaking_only() -> None:
    old = _sample_mcp_tool()
    new = json.loads(json.dumps(old))
    new["inputSchema"]["properties"]["cursor"] = {"type": "string"}
    new["inputSchema"]["properties"]["mode"]["enum"].append("hybrid")
    res = mod.diff_tool_schemas(old, new)
    assert res["has_breaking_changes"] is False
    assert res["breaking_count"] == 0
    assert res["non_breaking_count"] == 2


def test_generate_sample_payload_minimal_and_optional() -> None:
    schema = _sample_mcp_tool()["inputSchema"]
    minimal = mod.generate_sample_payload(schema, include_optional=False)
    assert minimal["schema_valid"] is True
    assert minimal["payload"] == {"query": "sample"}

    full = mod.generate_sample_payload(schema, include_optional=True)
    assert full["payload"]["limit"] == 1
    assert full["payload"]["mode"] == "local"
    assert full["payload"]["filters"] == {"tags": ["sample"]}


def test_error_handling_and_handle_tool_envelope() -> None:
    ok = mod.handle_tool("validate_json_schema", {"schema": {"type": "string"}, "payload": "hi"})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "validate_json_schema"
    assert ok["result"]["valid"] is True

    assert mod.handle_tool("unknown_tool", {})["ok"] is False
    assert mod.handle_tool("convert_tool_schema", {"tool": {}, "target_format": "xml"})["ok"] is False
    assert mod.handle_tool("convert_batch_schemas", {"tools": "not-a-list", "target_format": "mcp"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "generate_sample_payload", "--args", json.dumps({"schema": {"type": "object", "properties": {"url": {"type": "string", "format": "uri"}}, "required": ["url"]}})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["payload"] == {"url": "https://example.com"}

    assert mod.main(["--tool", "generate_sample_payload", "--args", "{bad"]) == 2
