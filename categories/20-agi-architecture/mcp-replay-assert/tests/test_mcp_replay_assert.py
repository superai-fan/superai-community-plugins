"""Unit tests for mcp-replay-assert."""

from __future__ import annotations

import pytest

from src.mcp_replay_assert import (
    PLUGIN_ID,
    TOOL_SPEC,
    assert_transcript_expectations,
    diff_transcripts,
    handle_tool_call,
    summarize_transcript,
    validate_transcript_contracts,
)


SPECS = [
    {
        "name": "search",
        "inputSchema": {
            "type": "object",
            "required": ["query"],
            "additionalProperties": False,
            "properties": {
                "query": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 20},
            },
        },
    },
    {
        "name": "answer",
        "inputSchema": {
            "type": "object",
            "required": ["status"],
            "properties": {"status": {"type": "string", "enum": ["ok", "fail"]}},
        },
    },
]

TRANSCRIPT = [
    {"tool": "search", "arguments": {"query": "caching", "limit": 5}, "response": {"hits": 3}, "latency_ms": 40},
    {"tool": "answer", "arguments": {"status": "ok"}, "response": {"meta": {"done": True}}, "latency_ms": 80},
]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-mcp-replay-assert"
    assert len(TOOL_SPEC) == 4


def test_validate_transcript_contracts_valid() -> None:
    res = validate_transcript_contracts(TRANSCRIPT, SPECS)
    assert res["contracts_valid"] is True
    assert res["violation_count"] == 0


def test_validate_transcript_contracts_catches_errors() -> None:
    bad = [
        {"tool": "search", "arguments": {"limit": 99, "extra": True}},
        {"tool": "ghost", "arguments": {}},
    ]
    res = validate_transcript_contracts(bad, SPECS)
    assert res["contracts_valid"] is False
    assert res["violation_count"] == 2


def test_assert_transcript_expectations_pass() -> None:
    res = assert_transcript_expectations(
        TRANSCRIPT,
        {
            "must_call": ["search", "answer"],
            "forbid_call": ["drop_db"],
            "ordered_pairs": [["search", "answer"]],
            "max_errors": 0,
            "response_equals": [{"tool": "answer", "path": "meta.done", "expected": True}],
        },
    )
    assert res["all_passed"] is True
    assert res["failed_checks"] == 0


def test_assert_transcript_expectations_fail() -> None:
    res = assert_transcript_expectations(TRANSCRIPT, {"ordered_pairs": [["answer", "search"]], "forbid_call": ["search"]})
    assert res["all_passed"] is False
    assert res["failed_checks"] == 2


def test_diff_transcripts() -> None:
    cand = [
        {"tool": "search", "arguments": {"query": "caching", "limit": 3}, "response": {"hits": 3}},
        {"tool": "answer", "arguments": {"status": "ok"}, "response": {"meta": {"done": True}}},
    ]
    res = diff_transcripts(TRANSCRIPT, cand)
    assert res["sequence_identical"] is True
    assert res["identical"] is False
    assert res["diffs"][0]["kind"] == "args_changed"


def test_summarize_transcript() -> None:
    res = summarize_transcript(TRANSCRIPT)
    assert res["step_count"] == 2
    assert res["total_latency_ms"] == 120.0
    assert res["error_rate"] == 0.0


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("summarize_transcript", {"transcript": TRANSCRIPT})
    assert res["plugin_id"] == PLUGIN_ID
    assert res["unique_tools"] == 2
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
