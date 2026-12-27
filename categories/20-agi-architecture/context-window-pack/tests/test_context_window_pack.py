"""Unit tests for context-window-pack plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_truncation,
    estimate_tokens,
    handle_tool_call,
    pack_context,
    plan_section_caps,
)
from src.context_window_pack import main


def _sample_blocks() -> list[dict]:
    return [
        {"id": "sys", "role": "system", "text": "You are a concise assistant.", "pinned": True, "tokens": 10},
        {"id": "dup1", "role": "chunk", "text": "Zero trust policy applies.", "priority": 0.9, "tokens": 10},
        {"id": "dup2", "role": "chunk", "text": "Zero trust policy applies.", "priority": 0.5, "tokens": 10},
        {"id": "long", "role": "chunk", "text": "Detailed evidence paragraph " * 12, "priority": 0.8, "tokens": 45, "truncatable": True},
        {"id": "old_chat", "role": "chat", "text": "Casual greeting earlier.", "priority": 0.2, "tokens": 15},
    ]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-context-window-pack"
    assert {t["name"] for t in TOOL_SPEC} == {
        "pack_context",
        "estimate_tokens",
        "plan_section_caps",
        "audit_truncation",
    }


def test_estimate_tokens_bilingual():
    res = estimate_tokens([{"id": "en", "text": "Hello world!"}, {"id": "zh", "text": "你好世界"}])
    assert res["block_count"] == 2
    assert res["total_tokens"] > 4
    assert res["blocks"][1]["cjk_chars"] == 4


def test_pack_context_dedups_and_truncates():
    res = pack_context(_sample_blocks(), budget_tokens=60, reserve_output_tokens=10, deduplicate=True, allow_truncation=True)
    packed_ids = {p["id"] for p in res["packed"]}
    assert "sys" in packed_ids
    assert "dup1" in packed_ids
    assert "dup2" not in packed_ids
    assert res["tokens_used"] <= 50
    assert res["truncated_count"] >= 1
    assert any(d["reason"] == "duplicate_content" for d in res["receipt"]["dropped"])


def test_pack_context_section_caps():
    blocks = [
        {"id": "c1", "role": "chunk", "text": "Chunk one", "tokens": 10, "priority": 0.9},
        {"id": "c2", "role": "chunk", "text": "Chunk two", "tokens": 10, "priority": 0.8},
        {"id": "m1", "role": "memory", "text": "Mem one", "tokens": 10, "priority": 0.5},
    ]
    res = pack_context(blocks, budget_tokens=40, allow_truncation=False, section_caps={"chunk": 12})
    assert res["tokens_by_role"]["chunk"] == 10
    assert any(d["reason"] == "section_cap_reached" for d in res["receipt"]["dropped"])


def test_audit_truncation_flags_pinned_omission():
    packed = pack_context(
        [{"id": "p1", "role": "system", "text": "Critical rule", "pinned": True, "tokens": 50}],
        budget_tokens=10,
        allow_truncation=False,
    )
    audit = audit_truncation(packed)
    assert audit["severity"] == "critical"
    assert audit["pinned_omissions"] == ["p1"]


def test_plan_section_caps():
    res = plan_section_caps(total_window_tokens=16000, reserve_output_tokens=2000)
    assert res["available_input_tokens"] == 14000
    assert res["allocated_sum"] <= 14000
    assert "system" in res["section_caps"]


def test_validation_errors():
    with pytest.raises(ValueError, match="non-negative"):
        pack_context([], budget_tokens=-1)
    with pytest.raises(ValueError, match="receipt"):
        audit_truncation({})
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_and_cli(capsys):
    res = handle_tool_call("pack_context", {"blocks": _sample_blocks(), "budget_tokens": 100})
    assert res["tokens_used"] <= 100
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"total_window_tokens": 8192, "reserve_output_tokens": 1024})
    assert main(["--tool", "plan_section_caps", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["available_input_tokens"] == 7168
