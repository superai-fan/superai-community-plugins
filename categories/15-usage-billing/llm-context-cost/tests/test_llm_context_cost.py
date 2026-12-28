"""Unit tests for llm-context-cost."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_history_strategies,
    estimate_monthly_chat_budget,
    find_compaction_trigger,
    handle_tool_call,
    simulate_conversation_cost,
)
from src.llm_context_cost import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-llm-context-cost"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "simulate_conversation_cost",
        "compare_history_strategies",
        "find_compaction_trigger",
        "estimate_monthly_chat_budget",
    }


def test_quadratic_growth_in_full_history():
    t10 = simulate_conversation_cost(turns=10, strategy="full_history")
    t20 = simulate_conversation_cost(turns=20, strategy="full_history")
    assert t20["total_input_tokens"] > t10["total_input_tokens"] * 2.5


def test_prefix_cache_and_window_beat_full():
    comp = compare_history_strategies(turns=30, system_tokens=2000, avg_user_tokens=200, avg_assistant_tokens=400)
    assert comp["cheapest_strategy"] != "full_history"
    assert comp["max_savings_pct"] > 30.0


def test_summary_compaction_invokes_summarizer():
    sim = simulate_conversation_cost(turns=20, strategy="summary_compaction", compact_every=5)
    assert sim["compaction_calls"] >= 3


def test_find_compaction_trigger():
    res = find_compaction_trigger(turns=30, system_tokens=1000, avg_user_tokens=200, avg_assistant_tokens=400)
    assert res["optimal_compact_every_turns"] >= 2
    assert len(res["sweep"]) >= 3


def test_estimate_monthly_chat_budget_and_dispatch():
    res = handle_tool_call(
        "estimate_monthly_chat_budget",
        {"monthly_conversations": 50_000, "turns_per_conversation": 20, "strategy": "prefix_cached"},
    )
    assert res["optimized_monthly_usd"] < res["baseline_monthly_usd"]
    assert res["annual_savings_usd"] == pytest.approx(res["monthly_savings_usd"] * 12.0, abs=0.2)


def test_single_turn_edge_case():
    res = simulate_conversation_cost(turns=1, strategy="prefix_cached")
    assert res["total_cached_read_tokens"] == 0.0


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        simulate_conversation_cost(turns=0)
    with pytest.raises(ValueError):
        simulate_conversation_cost(turns=5, strategy="unknown")
    with pytest.raises(ValueError):
        find_compaction_trigger(turns=2)
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
