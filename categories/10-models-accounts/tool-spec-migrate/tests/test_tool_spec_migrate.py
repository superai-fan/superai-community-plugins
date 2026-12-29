"""Tests for tool-spec-migrate plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import tool_spec_migrate as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

_MCP_TOOLS = [
    {
        "name": "lookup_order",
        "description": "Fetch order details by ID.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "order_id": {"type": "string", "minLength": 2},
                "include_items": {"type": "boolean"},
            },
            "required": ["order_id"],
            "additionalProperties": False,
        },
    }
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-tool-spec-migrate"
    assert manifest["slug"] == "tool-spec-migrate"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/tool-spec-migrate"
    assert manifest["zero_trust_verified"] is True
    tags_low = [t.lower() for t in manifest["intent_tags"]]
    assert 6 <= len(tags_low) <= 10 and len(tags_low) == len(set(tags_low))


def test_convert_mcp_to_openai_chat_and_strict() -> None:
    out = mod.convert_tools(_MCP_TOOLS, target_format="openai_chat", strict=True)
    assert out["source_format"] == "mcp"
    fn = out["tools"][0]["function"]
    assert fn["strict"] is True
    assert set(fn["parameters"]["required"]) == {"order_id", "include_items"}
    assert fn["parameters"]["additionalProperties"] is False


def test_convert_mcp_to_anthropic_and_responses() -> None:
    ant = mod.convert_tools(_MCP_TOOLS, target_format="anthropic")
    assert ant["tools"][0]["input_schema"]["type"] == "object"

    resp = mod.convert_tools(_MCP_TOOLS, target_format="openai_responses")
    assert resp["tools"][0]["type"] == "function"
    assert "parameters" in resp["tools"][0]


def test_convert_mcp_to_gemini_upper_types_and_warnings() -> None:
    gem = mod.convert_tools(_MCP_TOOLS, target_format="gemini")
    p = gem["tools"][0]["parameters"]
    assert p["type"] == "OBJECT"
    assert p["properties"]["order_id"]["type"] == "STRING"
    assert gem["warning_count"] >= 1


def test_check_roundtrip_all_vendors() -> None:
    for fmt in ("openai_chat", "openai_responses", "anthropic", "gemini"):
        rt = mod.check_roundtrip(_MCP_TOOLS, target_format=fmt)
        assert rt["lossless_core"] is True


def test_detect_format_and_list_formats() -> None:
    ant = mod.convert_tools(_MCP_TOOLS, target_format="anthropic")["tools"]
    assert mod.detect_format(ant)["detected_format"] == "anthropic"
    assert mod.list_formats()["format_count"] == 5


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("list_formats", {})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID

    assert mod.handle_tool("convert_tools", {"tools": _MCP_TOOLS, "target_format": "bogus"})["ok"] is False
    assert mod.handle_tool("convert_tools", {"tools": [], "target_format": "mcp"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    args = json.dumps({"tools": _MCP_TOOLS, "target_format": "anthropic"})
    assert mod.main(["--tool", "convert_tools", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["target_format"] == "anthropic"
