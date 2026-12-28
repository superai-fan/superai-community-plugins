"""Unit tests for offline-queue-sim."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compact_mutation_queue,
    compare_vector_clocks,
    handle_tool_call,
    merge_entity_states,
    simulate_reconnect_drain,
)
from src.offline_queue_sim import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-offline-queue-sim"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "compact_mutation_queue",
        "compare_vector_clocks",
        "merge_entity_states",
        "simulate_reconnect_drain",
    }


def test_compact_mutation_queue_dedup_coalesce_and_cancel() -> None:
    muts = [
        {"idempotency_key": "k1", "entity_id": "doc-1", "op": "update", "fields": {"title": "A"}, "ts": 1},
        {"idempotency_key": "k1", "entity_id": "doc-1", "op": "update", "fields": {"title": "A"}, "ts": 2},
        {"idempotency_key": "k2", "entity_id": "doc-1", "op": "update", "fields": {"body": "B"}, "ts": 3},
        {"idempotency_key": "k3", "entity_id": "tmp-1", "op": "create", "fields": {"name": "temp"}, "ts": 4},
        {"idempotency_key": "k4", "entity_id": "tmp-1", "op": "delete", "fields": {}, "ts": 5},
    ]
    out = compact_mutation_queue(muts, base_state={"doc-1": {"author": "alice"}})
    assert out["input_count"] == 5
    assert out["deduped_count"] == 1
    assert out["output_count"] == 1
    assert out["optimistic_state"]["doc-1"] == {"author": "alice", "title": "A", "body": "B"}
    assert "tmp-1" not in out["optimistic_state"]


def test_compare_vector_clocks_all_relations() -> None:
    assert compare_vector_clocks({"a": 1, "b": 2}, {"a": 1, "b": 2})["relation"] == "equal"
    assert compare_vector_clocks({"a": 1, "b": 1}, {"a": 1, "b": 2})["relation"] == "before"
    assert compare_vector_clocks({"a": 2, "b": 2}, {"a": 1, "b": 2})["relation"] == "after"
    conc = compare_vector_clocks({"a": 2, "b": 1}, {"a": 1, "b": 2})
    assert conc["relation"] == "concurrent"
    assert conc["is_conflict"] is True
    assert conc["merged_clock"] == {"a": 2, "b": 2}


def test_merge_entity_states_lww_and_manual_review() -> None:
    local = {"fields": {"title": "Mobile Edit", "tag": "ops"}, "clock": {"m": 2, "s": 1}, "ts": 200, "actor": "mobile"}
    remote = {"fields": {"title": "Server Edit", "priority": "high"}, "clock": {"m": 1, "s": 2}, "ts": 150, "actor": "server"}

    lww = merge_entity_states("task-1", local, remote, strategy="lww")
    assert lww["needs_manual_review"] is False
    assert lww["merged_fields"] == {"title": "Mobile Edit", "tag": "ops", "priority": "high"}
    assert lww["conflicting_keys"] == ["title"]

    manual = merge_entity_states("task-1", local, remote, strategy="manual_review")
    assert manual["needs_manual_review"] is True
    assert manual["merged_fields"]["title"] == {"local": "Mobile Edit", "remote": "Server Edit"}


def test_merge_entity_states_fast_forward() -> None:
    local = {"fields": {"v": 1}, "clock": {"m": 1}, "ts": 10}
    remote = {"fields": {"v": 2}, "clock": {"m": 2}, "ts": 20}
    res = merge_entity_states("item-9", local, remote)
    assert res["resolution"] == "fast_forward_remote"
    assert res["merged_fields"] == {"v": 2}


def test_simulate_reconnect_drain_deterministic_and_dlq() -> None:
    run1 = simulate_reconnect_drain(queue_size=12, batch_size=4, failure_rate=0.3, seed=7)
    run2 = simulate_reconnect_drain(queue_size=12, batch_size=4, failure_rate=0.3, seed=7)
    assert run1 == run2
    assert run1["delivered"] + run1["dlq"] == 12
    assert run1["batch_count"] == 3

    always_fail = simulate_reconnect_drain(queue_size=6, batch_size=3, failure_rate=0.95, max_retries=0, seed=1)
    assert always_fail["batch_count"] == 2
    assert always_fail["delivered"] + always_fail["dlq"] == 6


def test_simulate_reconnect_drain_zero_and_invalid() -> None:
    zero = simulate_reconnect_drain(queue_size=0)
    assert zero["success_rate"] == 1.0
    assert zero["batch_count"] == 0
    with pytest.raises(ValueError, match="non-negative"):
        simulate_reconnect_drain(queue_size=-5)


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("compare_vector_clocks", {"clock_a": {"x": 1}, "clock_b": {"x": 2}})
    assert res["relation"] == "before"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
