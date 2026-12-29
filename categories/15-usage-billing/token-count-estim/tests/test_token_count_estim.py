"""Tests for token-count-estim plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import token_count_estim as mod  # noqa: E402


def test_estimate_tokens_bilingual_and_json() -> None:
    empty = mod.handle_tool("estimate_tokens", {"text": ""})
    assert empty["ok"] is True and empty["result"]["estimated_tokens"] == 0

    cjk = mod.handle_tool("estimate_tokens", {"text": "你好世界，今天天气很好"})
    assert cjk["ok"] is True
    assert cjk["result"]["detected_mode"] == "cjk"
    assert cjk["result"]["estimated_tokens"] >= 8

    js = mod.handle_tool("estimate_tokens", {"text": '{"model": "fast", "tokens": 12345}'})
    assert js["ok"] is True
    assert js["result"]["detected_mode"] == "json"
    assert js["result"]["breakdown"]["number_tokens"] >= 1


def test_estimate_tokens_profiles_ordering() -> None:
    text = "人工智能系统估算 tokens with structured payload 2026"
    compact = mod.handle_tool("estimate_tokens", {"text": text, "profile": "compact_bpe"})["result"]["estimated_tokens"]
    strict = mod.handle_tool("estimate_tokens", {"text": text, "profile": "cjk_conservative"})["result"]["estimated_tokens"]
    assert strict >= compact


def test_count_message_tokens_with_tools() -> None:
    messages = [
        {"role": "system", "content": "You are a concise assistant."},
        {"role": "user", "name": "alice", "content": "Summarize billing metrics."},
        {"role": "assistant", "content": None, "tool_calls": [{"name": "get_bill", "arguments": {"month": "2026-01"}}]},
    ]
    tools = [{"name": "get_bill", "description": "Fetch monthly bill", "parameters": {"type": "object"}}]
    res = mod.handle_tool("count_message_tokens", {"messages": messages, "tools": tools})
    assert res["ok"] is True
    data = res["result"]
    assert data["overhead_tokens"] > 12
    assert data["tool_schema_tokens"] > 10
    assert data["total_tokens"] == data["content_tokens"] + data["overhead_tokens"] + data["tool_schema_tokens"]


def test_check_context_fit_pass_and_overflow() -> None:
    fit_res = mod.handle_tool(
        "check_context_fit",
        {"text": "short prompt", "reserve_output_tokens": 512, "context_window": 4096},
    )
    assert fit_res["ok"] is True
    assert fit_res["result"]["fits"] is True
    assert fit_res["result"]["headroom_tokens"] > 3000

    over_res = mod.handle_tool(
        "check_context_fit",
        {"text": "word " * 4000, "reserve_output_tokens": 2000, "context_window": 4096},
    )
    assert over_res["ok"] is True
    assert over_res["result"]["fits"] is False
    assert over_res["result"]["headroom_tokens"] < 0


def test_errors_and_invalid_inputs() -> None:
    assert mod.handle_tool("estimate_tokens", {"text": 123})["ok"] is False
    assert mod.handle_tool("estimate_tokens", {"text": "hi", "profile": "bad"})["ok"] is False
    assert mod.handle_tool("check_context_fit", {})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-token-count-estim"
    assert len(listed["tools"]) == 3

    rc = mod.main(["--tool", "estimate_tokens", "--args", json.dumps({"text": "hello world"})])
    assert rc == 0
    assert json.loads(capsys.readouterr().out)["result"]["estimated_tokens"] >= 2


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID == "superai-token-count-estim"
    assert manifest["category"] == "用量与计费"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["homepage"] == "https://superai.fan/plugins/token-count-estim"
    assert len(manifest) == 14
