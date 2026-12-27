"""Unit tests for agent-state-guard."""

from __future__ import annotations

import pytest

from src.agent_state_guard import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_allowed_events,
    handle_tool_call,
    render_fsm_mermaid,
    simulate_fsm_trace,
    validate_fsm_spec,
)


VALID_FSM = {
    "initial": "idle",
    "terminals": ["done", "failed"],
    "states": ["idle", "planning", "review", "done", "failed"],
    "transitions": [
        {"from": "idle", "event": "start", "to": "planning"},
        {"from": "planning", "event": "submit", "to": "review"},
        {"from": "review", "event": "approve", "to": "done", "guard": {"key": "risk", "op": "in", "value": ["low", "medium"]}},
        {"from": "review", "event": "escalate", "to": "failed"},
    ],
}


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-agent-state-guard"
    assert len(TOOL_SPEC) == 4


def test_validate_fsm_spec_valid() -> None:
    res = validate_fsm_spec(VALID_FSM)
    assert res["valid"] is True
    assert res["unreachable_states"] == []
    assert res["dead_end_states"] == []


def test_validate_fsm_detects_unreachable_and_dead_end() -> None:
    broken = {
        "initial": "idle",
        "terminals": ["done"],
        "states": ["idle", "trap", "orphan", "done"],
        "transitions": [{"from": "idle", "event": "go", "to": "trap"}],
    }
    res = validate_fsm_spec(broken)
    assert res["valid"] is False
    assert "orphan" in res["unreachable_states"]
    assert "trap" in res["dead_end_states"]


def test_simulate_fsm_trace_accepts_and_guards() -> None:
    ok = simulate_fsm_trace(
        VALID_FSM,
        [{"event": "start"}, {"event": "submit"}, {"event": "approve", "context_patch": {"risk": "low"}}],
    )
    assert ok["trace_valid"] is True
    assert ok["ended_in_terminal"] is True
    assert ok["final_state"] == "done"

    blocked = simulate_fsm_trace(
        VALID_FSM,
        [{"event": "start"}, {"event": "submit"}, {"event": "approve", "context_patch": {"risk": "high"}}],
    )
    assert blocked["trace_valid"] is False
    assert blocked["rejected_events"] == 1
    assert blocked["final_state"] == "review"


def test_compute_allowed_events() -> None:
    res = compute_allowed_events(VALID_FSM, "review", context={"risk": "high"})
    assert [a["event"] for a in res["allowed"]] == ["escalate"]
    assert [b["event"] for b in res["blocked_by_guard"]] == ["approve"]


def test_render_fsm_mermaid() -> None:
    res = render_fsm_mermaid(VALID_FSM)
    assert res["mermaid"].startswith("stateDiagram-v2")
    assert "[*] --> idle" in res["mermaid"]
    assert "done --> [*]" in res["mermaid"]


def test_invalid_fsm_raises() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        validate_fsm_spec({"states": []})


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("validate_fsm_spec", {"fsm": VALID_FSM})
    assert res["plugin_id"] == PLUGIN_ID
    assert res["valid"] is True
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
