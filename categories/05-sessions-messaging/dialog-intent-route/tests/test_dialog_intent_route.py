"""Tests for dialog-intent-route plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import dialog_intent_route as mod  # noqa: E402


def test_classify_english_and_chinese_intents() -> None:
    en = mod.handle_tool("classify_intent", {"text": "Please rewind to checkpoint and diff the branch"})
    assert en["ok"] is True
    assert en["result"]["top_intent"]["intent"] == "branch_rewind"
    assert en["result"]["top_intent"]["target_plugin"] == "superai-chat-branch-rewind"
    assert en["result"]["top_intent"]["confidence"] > 0.5

    zh = mod.handle_tool("classify_intent", {"text": "帮我把多个渠道的重复消息去重并合并"})
    assert zh["ok"] is True
    assert zh["result"]["language"] == "zh"
    assert zh["result"]["top_intent"]["intent"] == "dedup_merge"


def test_extract_slots_bilingual() -> None:
    text = 'Export "Q4 Review" as md with max_tokens=256 on 2026-12-28 #ops https://example.com/report'
    res = mod.handle_tool("extract_slots", {"text": text})
    assert res["ok"] is True
    slots = res["result"]["slots"]
    assert slots["format"] == "markdown"
    assert slots["max_tokens"] == 256
    assert slots["dates"] == ["2026-12-28"]
    assert slots["tags"] == ["ops"]
    assert slots["quoted_terms"] == ["Q4 Review"]
    assert slots["urls"] == ["https://example.com/report"]


def test_multi_turn_context_carryover() -> None:
    res = mod.handle_tool(
        "route_conversation",
        {
            "messages": [
                {"role": "user", "content": "帮我把这段长对话导出为 markdown 文件"},
                {"role": "assistant", "content": "好的，需要加标签吗？"},
                {"role": "user", "content": "换成 html #archive"},
            ]
        },
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["intent"] == "export_chat"
    assert data["target_plugin"] == "superai-chat-export-studio"
    assert data["slots"]["format"] == "html"
    assert data["slots"]["tags"] == ["archive"]
    assert data["turn_count"] == 2


def test_followup_inherits_intent_and_low_conf_clarification() -> None:
    res = mod.handle_tool(
        "route_conversation",
        {
            "messages": [
                {"role": "user", "content": "Search previous chat for BM25 notes"},
                {"role": "assistant", "content": "Found 3 hits."},
                {"role": "user", "content": "Yes please"},
            ]
        },
    )
    assert res["ok"] is True
    assert res["result"]["context_inherited"] is True
    assert res["result"]["intent"] == "search_chats"

    ambig = mod.handle_tool("route_conversation", {"messages": [{"role": "user", "content": "hmm ok"}]})
    assert ambig["ok"] is True
    assert ambig["result"]["needs_clarification"] is True


def test_custom_route_and_errors() -> None:
    res = mod.handle_tool(
        "classify_intent",
        {
            "text": "Run voice transcription now",
            "custom_routes": [
                {
                    "intent": "voice_transcribe",
                    "target_plugin": "superai-voice-notes",
                    "target_category": "语音与音频",
                    "keywords": ["voice", "transcription"],
                }
            ],
        },
    )
    assert res["ok"] is True
    assert res["result"]["top_intent"]["intent"] == "voice_transcribe"
    assert mod.handle_tool("classify_intent", {"text": ""})["ok"] is False
    assert mod.handle_tool("route_conversation", {"messages": []})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_main() -> None:
    assert mod.main(["--list-tools"]) == 0
    assert mod.main(["--tool", "classify_intent", "--args", json.dumps({"text": "compact this chat"})]) == 0
    assert mod.main(["--tool", "classify_intent", "--args", "{bad"]) == 2


def test_manifest_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == "superai-dialog-intent-route"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
