"""Tests for superai-prompt-schema-adapt."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import prompt_schema_adapt as mod  # noqa: E402


def _openai_payload() -> dict:
    return {
        "model": "demo-chat",
        "temperature": 1.6,
        "top_p": 0.9,
        "max_tokens": 512,
        "stop": ["DONE"],
        "messages": [
            {"role": "system", "content": "Be brief."},
            {"role": "user", "content": "Weather in Tokyo?"},
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {"id": "c1", "type": "function", "function": {"name": "get_weather", "arguments": '{"city":"Tokyo"}'}}
                ],
            },
            {"role": "tool", "tool_call_id": "c1", "name": "get_weather", "content": "Sunny 22C"},
        ],
        "tools": [
            {"type": "function", "function": {"name": "get_weather", "description": "Lookup weather", "parameters": {"type": "object", "properties": {"city": {"type": "string"}}}}}
        ],
    }


def test_manifest_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID == "superai-prompt-schema-adapt"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["license"] == "MIT"
    assert len(manifest) == 14


def test_openai_to_anthropic_clamps_temperature() -> None:
    res = mod.translate_payload("openai", "anthropic", _openai_payload())
    assert any("clamped:temperature:1.6->1.0" in w for w in res["warnings"])
    out = res["payload"]
    assert out["system"] == "Be brief."
    assert out["temperature"] == 1.0
    assert out["stop_sequences"] == ["DONE"]
    assert out["tools"][0]["input_schema"]["type"] == "object"
    assert out["messages"][1]["content"][0]["type"] == "tool_use"
    assert out["messages"][2]["content"][0]["type"] == "tool_result"


def test_anthropic_to_gemini_and_back_to_openai() -> None:
    anth = mod.translate_payload("openai", "anthropic", _openai_payload())["payload"]
    gem = mod.translate_payload("anthropic", "gemini", anth)["payload"]
    assert "system_instruction" in gem
    assert gem["generationConfig"]["maxOutputTokens"] == 512
    assert gem["tools"][0]["functionDeclarations"][0]["name"] == "get_weather"

    back = mod.translate_payload("gemini", "openai", gem)["payload"]
    assert back["messages"][0] == {"role": "system", "content": "Be brief."}
    assert back["messages"][1]["content"] == "Weather in Tokyo?"


def test_validate_payload_catches_errors_and_warnings() -> None:
    ok = mod.validate_payload("openai", _openai_payload())
    assert ok["valid"] is True
    assert ok["message_count"] == 3
    assert ok["tool_count"] == 1

    bad = mod.validate_payload("openai", {"messages": [{"role": "user", "content": "hi\x07"}]}, max_total_chars=1)
    assert bad["valid"] is False
    assert any(e.startswith("total_chars_exceeded") for e in bad["errors"])
    assert "control_char_in_message_0" in bad["warnings"]

    empty = mod.validate_payload("openai", {"messages": []})
    assert empty["valid"] is False and "messages_empty" in empty["errors"]


def test_stop_truncation_and_normalized_passthrough() -> None:
    payload = {"messages": [{"role": "user", "content": "x"}], "stop": ["a", "b", "c", "d", "e", "f"]}
    res = mod.translate_payload("openai", "openai", payload)
    assert len(res["payload"]["stop"]) == 4
    assert any("truncated_stop" in w for w in res["warnings"])


def test_handle_tool_and_cli(capsys) -> None:
    assert mod.handle_tool("list_provider_limits", {})["ok"] is True
    assert mod.handle_tool("translate_payload", {"source_format": "bad", "target_format": "openai", "payload": {}})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 3

    args = json.dumps({"format": "openai", "payload": {"messages": [{"role": "user", "content": "ping"}]}})
    assert mod.main(["--tool", "validate_payload", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["valid"] is True
