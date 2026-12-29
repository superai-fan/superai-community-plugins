"""Tests for stream-sse-parser plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import stream_sse_parser as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-stream-sse-parser"
    assert manifest["slug"] == "stream-sse-parser"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/stream-sse-parser"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_parse_sse_chunks_fragmented_and_crlf() -> None:
    chunks = [": keepalive\r\nre", "try: 1500\r\nid: 1\r\nevent: update\r\nda", "ta: line1\ndata: line2\r\n\r\n"]
    res = mod.parse_sse_chunks(chunks=chunks)
    assert res["comment_keepalives"] == 1
    assert res["retry_ms"] == 1500
    assert res["event_count"] == 1
    assert res["events"][0]["event"] == "update"
    assert res["events"][0]["id"] == "1"
    assert res["events"][0]["data"] == "line1\nline2"


def test_reassemble_openai_text_and_tool_calls() -> None:
    frames = [
        'data: {"choices":[{"delta":{"content":"Hel"}}]}\n\n',
        'data: {"choices":[{"delta":{"content":"lo!"}}]}\n\n',
        'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"id":"tc1","function":{"name":"sum","arguments":"{\\"a\\":"}}]}}]}\n\n',
        'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"function":{"arguments":"1}"}}]},"finish_reason":"tool_calls"}]}\n\n',
        "data: [DONE]\n\n",
    ]
    res = mod.reassemble_llm_stream(chunks=frames)
    assert res["provider"] == "openai"
    assert res["text"] == "Hello!"
    assert res["saw_done"] is True
    assert res["finish_reason"] == "tool_calls"
    assert res["tool_calls"] == [{"index": 0, "id": "tc1", "name": "sum", "arguments": '{"a":1}'}]


def test_reassemble_anthropic_stream() -> None:
    raw = (
        'event: content_block_start\ndata: {"type":"content_block_start","index":1,"content_block":{"type":"tool_use","id":"u1","name":"lookup"}}\n\n'
        'event: content_block_delta\ndata: {"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":"Ok "}}\n\n'
        'event: content_block_delta\ndata: {"type":"content_block_delta","index":1,"delta":{"type":"input_json_delta","partial_json":"{\\"q\\":\\"x\\"}"}}\n\n'
        'event: message_delta\ndata: {"type":"message_delta","delta":{"stop_reason":"end_turn"},"usage":{"output_tokens":5}}\n\n'
        'event: message_stop\ndata: {"type":"message_stop"}\n\n'
    )
    res = mod.reassemble_llm_stream(raw=raw)
    assert res["provider"] == "anthropic"
    assert res["text"] == "Ok "
    assert res["tool_calls"][0]["name"] == "lookup"
    assert res["tool_calls"][0]["arguments"] == '{"q":"x"}'
    assert res["saw_done"] is True


def test_reassemble_gemini_stream() -> None:
    raw = (
        'data: {"candidates":[{"content":{"parts":[{"text":"Hi "}]}}]}\n\n'
        'data: {"candidates":[{"content":{"parts":[{"text":"Gemini"}]},"finishReason":"STOP"}]}\n\n'
    )
    res = mod.reassemble_llm_stream(raw=raw)
    assert res["provider"] == "gemini"
    assert res["text"] == "Hi Gemini"
    assert res["finish_reason"] == "STOP"
    assert res["saw_done"] is True


def test_audit_stream_health_detects_gaps_and_errors() -> None:
    raw = (
        'id: 1\ndata: {"choices":[{"delta":{"content":"a"}}]}\n\n'
        'id: 4\ndata: {broken\n\n'
        'event: error\ndata: upstream reset\n'
    )
    audit = mod.audit_stream_health(raw=raw)
    assert audit["healthy"] is False
    codes = {i["code"] for i in audit["issues"]}
    assert {"malformed_json_frame", "error_event", "incomplete_eof_frame", "missing_done_marker", "sequence_id_gap"} <= codes


def test_encode_sse_events_roundtrip() -> None:
    enc = mod.encode_sse_events([{"id": "7", "event": "delta", "retry": 500, "data": {"msg": "hi"}}])
    parsed = mod.parse_sse_chunks(raw=enc["sse_text"])
    assert parsed["events"][0]["id"] == "7"
    assert parsed["events"][0]["event"] == "delta"
    assert json.loads(parsed["events"][0]["data"]) == {"msg": "hi"}


def test_handle_tool_envelope_and_cli(capsys) -> None:
    assert mod.handle_tool("parse_sse_chunks", {})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    args = json.dumps({"raw": "data: hello\n\n"})
    assert mod.main(["--tool", "parse_sse_chunks", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["events"][0]["data"] == "hello"
