"""Unit tests for agent-memory-ttl."""

from __future__ import annotations

import pytest

from src.agent_memory_ttl import (
    PLUGIN_ID,
    TOOL_SPEC,
    enforce_tier_budgets,
    handle_tool_call,
    plan_tier_transitions,
    score_memory_entries,
    simulate_ttl_horizon,
)


SAMPLE_ENTRIES = [
    {"id": "w_hot", "tier": "working", "tokens": 120, "age_hours": 0.2, "salience": 0.92, "access_count": 5},
    {"id": "w_old", "tier": "working", "tokens": 80, "age_hours": 10.0, "salience": 0.3, "access_count": 1},
    {"id": "w_pin", "tier": "working", "tokens": 100, "age_hours": 48.0, "salience": 0.2, "access_count": 1, "pinned": True},
    {"id": "e_core", "tier": "episodic", "tokens": 200, "age_hours": 2.0, "salience": 0.95, "access_count": 6},
    {"id": "s_old", "tier": "semantic", "tokens": 300, "age_hours": 5000.0, "salience": 0.5, "access_count": 1},
]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-agent-memory-ttl"
    assert len(TOOL_SPEC) == 4
    names = {t["name"] for t in TOOL_SPEC}
    assert {"score_memory_entries", "plan_tier_transitions", "enforce_tier_budgets", "simulate_ttl_horizon"} == names


def test_score_memory_entries_ordering_and_pinned() -> None:
    res = score_memory_entries(SAMPLE_ENTRIES)
    assert res["entry_count"] == 5
    scores = {r["id"]: r for r in res["scored_entries"]}
    assert scores["w_hot"]["retention_score"] > scores["w_old"]["retention_score"]
    assert scores["w_pin"]["ttl_expired"] is False
    assert scores["w_pin"]["retention_score"] >= 0.95
    assert scores["w_old"]["ttl_expired"] is True


def test_plan_tier_transitions_actions() -> None:
    res = plan_tier_transitions(SAMPLE_ENTRIES)
    by_id = {t["id"]: t for t in res["transitions"]}
    assert by_id["w_hot"]["action"] == "promote"
    assert by_id["w_hot"]["to_tier"] == "episodic"
    assert by_id["w_old"]["action"] == "evict"
    assert by_id["w_pin"]["action"] == "keep"
    assert by_id["e_core"]["action"] == "promote"
    assert by_id["e_core"]["to_tier"] == "semantic"
    assert by_id["s_old"]["action"] == "evict"
    assert res["tokens_reclaimed"] == 380


def test_enforce_tier_budgets_spill_and_evict() -> None:
    entries = [
        {"id": "p1", "tier": "working", "tokens": 100, "age_hours": 0.1, "salience": 0.9, "access_count": 3},
        {"id": "p2", "tier": "working", "tokens": 120, "age_hours": 0.5, "salience": 0.4, "access_count": 1},
        {"id": "p3", "tier": "semantic", "tokens": 200, "age_hours": 1.0, "salience": 0.8, "access_count": 2},
        {"id": "p4", "tier": "semantic", "tokens": 200, "age_hours": 10.0, "salience": 0.2, "access_count": 1},
    ]
    res = enforce_tier_budgets(entries, budgets={"working": 150, "episodic": 200, "semantic": 250})
    assert res["tier_usage"]["working"]["used_tokens"] == 100
    assert any(s["id"] == "p2" and s["to_tier"] == "episodic" for s in res["spilled"])
    assert any(e["id"] == "p4" and e["reason"] == "budget_overflow" for e in res["evicted"])


def test_simulate_ttl_horizon_monotone_decay() -> None:
    res = simulate_ttl_horizon(SAMPLE_ENTRIES, horizons_hours=[0, 24, 240])
    alive_counts = [row["alive_count"] for row in res["timeline"]]
    assert alive_counts[0] >= alive_counts[1] >= alive_counts[2]
    assert res["timeline"][-1]["alive_count"] >= 1  # pinned entry survives


def test_invalid_tier_raises() -> None:
    with pytest.raises(ValueError, match="Invalid tier"):
        score_memory_entries([{"id": "bad", "tier": "archive"}])


def test_invalid_weights_raises() -> None:
    with pytest.raises(ValueError, match="positive"):
        score_memory_entries(SAMPLE_ENTRIES, weights={"recency": 0, "salience": 0, "frequency": 0})


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("plan_tier_transitions", {"entries": SAMPLE_ENTRIES})
    assert res["plugin_id"] == PLUGIN_ID
    assert "action_counts" in res
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nonexistent_tool", {})
