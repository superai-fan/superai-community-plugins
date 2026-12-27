"""Unit tests for agent-cost-guard."""

from __future__ import annotations

import pytest

from src.agent_cost_guard import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_step_gate,
    forecast_session_runway,
    handle_tool_call,
    record_session_ledger,
    summarize_model_breakdown,
)


EVENTS = [
    {"model": "standard", "role": "planner", "input_tokens": 10000, "cached_tokens": 6000, "output_tokens": 1000},
    {"model": "lite", "role": "worker", "input_tokens": 8000, "cached_tokens": 0, "output_tokens": 2000},
    {"model": "flagship", "role": "reviewer", "input_tokens": 5000, "cached_tokens": 1000, "output_tokens": 1500},
]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-agent-cost-guard"
    assert len(TOOL_SPEC) == 4


def test_record_session_ledger_ok_and_savings() -> None:
    res = record_session_ledger(EVENTS, budget_usd=1.0, warn_ratio=0.75)
    assert res["status"] == "ok"
    assert res["step_count"] == 3
    assert res["cache_saved_usd"] > 0
    assert res["cache_hit_ratio"] > 0.2


def test_record_session_ledger_warn_and_hard_stop() -> None:
    warn_res = record_session_ledger(EVENTS, budget_usd=0.14, warn_ratio=0.75)
    assert warn_res["status"] == "warn"
    stop_res = record_session_ledger(EVENTS, budget_usd=0.05)
    assert stop_res["status"] == "hard_stop"
    tok_stop = record_session_ledger(EVENTS, budget_usd=10.0, token_cap=1000)
    assert tok_stop["status"] == "hard_stop"


def test_check_step_gate_blocks_overflow() -> None:
    ok = check_step_gate(EVENTS, {"model": "lite", "input_tokens": 1000, "output_tokens": 200}, budget_usd=0.2)
    assert ok["allowed"] is True
    blocked = check_step_gate(EVENTS, {"model": "flagship", "input_tokens": 50000, "output_tokens": 5000}, budget_usd=0.2)
    assert blocked["allowed"] is False
    assert "budget_usd_exceeded" in blocked["blocked_reasons"]


def test_summarize_model_breakdown_shares() -> None:
    res = summarize_model_breakdown(EVENTS)
    total_pct = sum(v["share_pct"] for v in res["by_model"].values())
    assert 99.5 <= total_pct <= 100.5
    assert set(res["by_role"].keys()) == {"planner", "worker", "reviewer"}


def test_forecast_session_runway() -> None:
    res = forecast_session_runway(EVENTS, budget_usd=0.5, window_size=2)
    assert res["avg_cost_per_step_usd"] > 0
    assert res["estimated_turns_remaining"] is not None and res["estimated_turns_remaining"] >= 1


def test_invalid_events_type_raises() -> None:
    with pytest.raises(ValueError, match="list"):
        record_session_ledger("bad")  # type: ignore[arg-type]


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("record_session_ledger", {"events": EVENTS, "budget_usd": 2.0})
    assert res["plugin_id"] == PLUGIN_ID
    assert res["status"] == "ok"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
