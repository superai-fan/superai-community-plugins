"""Tests for chat-auto-compact plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import chat_auto_compact as mod  # noqa: E402


def _sample_conversation() -> list[dict]:
    filler = "We reviewed several layout alternatives and discussed general phrasing preferences. " * 6
    return [
        {"role": "system", "content": "You are a helpful engineering assistant."},
        {"role": "user", "content": f"Initial brainstorm. {filler}"},
        {"role": "assistant", "content": "We decided to release v2.4.0 on 2026-12-30 after completing audits."},
        {"role": "user", "content": "TODO: finalize API_TOKEN_POLICY doc and update `schema.json`."},
        {"role": "assistant", "content": f"Additional notes about formatting. {filler}"},
        {"role": "user", "content": "我们决定采用方案 B，并把截止日期定在 2026-12-31。"},
        {"role": "assistant", "content": "Latest reply kept verbatim."},
        {"role": "user", "content": "Can you verify the final summary?"},
    ]


def test_estimate_tokens_bilingual() -> None:
    en_res = mod.handle_tool("estimate_tokens", {"text": "Hello world from SuperAI"})
    zh_res = mod.handle_tool("estimate_tokens", {"text": "你好世界，这是长对话压缩测试"})
    assert en_res["ok"] and en_res["result"]["total_tokens"] >= 4
    assert zh_res["ok"] and zh_res["result"]["total_tokens"] >= 10
    msg_res = mod.handle_tool("estimate_tokens", {"messages": _sample_conversation()})
    assert msg_res["ok"] and msg_res["result"]["message_count"] == 8
    assert msg_res["result"]["total_tokens"] > 100


def test_compact_under_budget_noop() -> None:
    msgs = [{"role": "user", "content": "Short ping"}, {"role": "assistant", "content": "Short pong"}]
    res = mod.handle_tool("compact_conversation", {"messages": msgs, "max_tokens": 500})
    assert res["ok"] is True
    assert res["result"]["compacted"] is False
    assert res["result"]["saved_tokens"] == 0
    assert len(res["result"]["messages"]) == 2


def test_compact_preserves_system_recent_and_decisions() -> None:
    res = mod.handle_tool(
        "compact_conversation",
        {"messages": _sample_conversation(), "max_tokens": 220, "keep_last": 2, "max_key_points": 6},
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["compacted"] is True
    assert data["saved_tokens"] > 0
    assert data["compacted_tokens"] < data["original_tokens"]
    assert data["messages"][0]["role"] == "system"
    assert data["messages"][-1]["content"] == "Can you verify the final summary?"
    assert "v2.4.0" in data["summary"] or "v2.4.0" in " ".join(data["entities"])
    assert data["dropped_count"] >= 4


def test_extract_key_points_identifies_actions_and_entities() -> None:
    res = mod.handle_tool("extract_key_points", {"messages": _sample_conversation(), "top_k": 6})
    assert res["ok"] is True
    data = res["result"]
    assert any("decided" in d.lower() or "决定" in d for d in data["decisions"])
    assert any("todo" in a.lower() for a in data["actions"])
    assert "2026-12-30" in data["entities"]
    assert "schema.json" in data["entities"]


def test_compact_invalid_inputs_and_unknown_tool() -> None:
    bad_msgs = mod.handle_tool("compact_conversation", {"messages": "not-a-list"})
    assert bad_msgs["ok"] is False
    bad_budget = mod.handle_tool("compact_conversation", {"messages": [], "max_tokens": 5})
    assert bad_budget["ok"] is False
    bad_role = mod.handle_tool("extract_key_points", {"messages": [{"content": "no role"}]})
    assert bad_role["ok"] is False
    unknown = mod.handle_tool("nonexistent_tool", {})
    assert unknown["ok"] is False and "Unknown tool" in unknown["error"]


def test_cli_main_list_and_invoke(capsys) -> None:
    rc_list = mod.main(["--list-tools"])
    assert rc_list == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-chat-auto-compact"
    assert len(listed["tools"]) == 3

    rc_call = mod.main(["--tool", "estimate_tokens", "--args", json.dumps({"text": "Compact me"})])
    assert rc_call == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["total_tokens"] > 0

    rc_bad = mod.main(["--tool", "estimate_tokens", "--args", "{broken"])
    assert rc_bad == 2


def test_manifest_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == "superai-chat-auto-compact"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert manifest["homepage"] == "https://superai.fan/plugins/chat-auto-compact"
