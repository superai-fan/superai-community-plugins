"""Unit tests for prompt-token-pack."""

from __future__ import annotations

import pytest

from src.prompt_token_pack import (
    PLUGIN_ID,
    TOOL_SPEC,
    allocate_proportional_budget,
    allocate_waterfill_budget,
    audit_budget_utilization,
    handle_tool_call,
    pack_rag_prompt,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-prompt-token-pack"
    assert len(TOOL_SPEC) == 4


def test_allocate_waterfill_spills_small_slot() -> None:
    res = allocate_waterfill_budget({"small": 50, "med": 300, "big": 500}, total_budget=500)
    assert res["allocations"]["small"] == 50
    assert res["allocated_total"] == 500
    assert res["unused_tokens"] == 0


def test_allocate_waterfill_respects_mins() -> None:
    res = allocate_waterfill_budget({"a": 200, "b": 200}, total_budget=180, mins={"a": 120})
    assert res["allocations"]["a"] >= 120
    assert res["allocated_total"] == 180


def test_allocate_proportional_budget_weights() -> None:
    res = allocate_proportional_budget({"high": 500, "low": 500}, total_budget=400, weights={"high": 3.0, "low": 1.0})
    assert res["allocations"]["high"] > res["allocations"]["low"]
    assert res["allocated_total"] == 400


def test_pack_rag_prompt_respects_budget() -> None:
    docs = [
        {"id": "d1", "score": 0.9, "text": "alpha beta gamma delta " * 40},
        {"id": "d2", "score": 0.4, "text": "epsilon zeta eta theta " * 40},
    ]
    res = pack_rag_prompt("Summarize alpha", docs, system_prompt="Be brief.", total_budget=300, reserved_output_tokens=100)
    assert res["budget_respected"] is True
    assert res["total_input_tokens_used"] <= res["usable_input_budget"]
    assert len(res["receipts"]) == 2


def test_audit_budget_utilization() -> None:
    res = audit_budget_utilization({"a": 100, "b": 200}, {"a": 100, "b": 100}, total_budget=250)
    assert res["utilization_ratio"] == 0.8
    assert res["slot_loss_ratios"]["a"] == 0.0
    assert res["slot_loss_ratios"]["b"] == 0.5


def test_empty_demands_raises() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        allocate_waterfill_budget({}, 100)


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("allocate_waterfill_budget", {"demands": {"x": 100, "y": 100}, "total_budget": 120})
    assert res["plugin_id"] == PLUGIN_ID
    assert res["allocated_total"] == 120
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
