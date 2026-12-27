"""Unit tests for event-dedup-window."""

from __future__ import annotations

import json

import pytest

from src.event_dedup_window import (
    PLUGIN_ID,
    TOOL_SPEC,
    evaluate_watermark_lag,
    handle_tool_call,
    main,
    plan_dlq_replay,
    simulate_dedup_stream,
    simulate_outbox_relay,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-event-dedup-window"
    assert [t["name"] for t in TOOL_SPEC] == [
        "simulate_dedup_stream",
        "simulate_outbox_relay",
        "evaluate_watermark_lag",
        "plan_dlq_replay",
    ]


def test_simulate_dedup_stream_outcomes() -> None:
    events = [
        {"event_id": "e1", "event_time": "2026-06-25T10:00:00Z", "arrival_time": "2026-06-25T10:00:05Z"},
        {"event_id": "e1", "event_time": "2026-06-25T10:00:00Z", "arrival_time": "2026-06-25T10:01:00Z"},
        {"event_id": "e2", "event_time": "2026-06-25T10:10:00Z", "arrival_time": "2026-06-25T10:10:05Z"},
        {"event_id": "e3", "event_time": "2026-06-25T10:02:00Z", "arrival_time": "2026-06-25T10:10:10Z"},
        {"event_id": "e1", "event_time": "2026-06-25T10:12:00Z", "arrival_time": "2026-06-25T10:15:00Z"},
    ]
    res = simulate_dedup_stream(events, dedup_window_seconds=600, allowed_lateness_seconds=120)
    assert res["summary"]["processed"] == 2
    assert res["summary"]["duplicate_dropped"] == 1
    assert res["summary"]["late_to_dlq"] == 1
    assert res["summary"]["reprocessed_after_eviction"] == 1


def test_simulate_outbox_relay_deterministic() -> None:
    r1 = simulate_outbox_relay(pending_events=40, batch_size=10, max_polls=10, failure_rate_pct=15, max_retries=3, seed=7)
    r2 = simulate_outbox_relay(pending_events=40, batch_size=10, max_polls=10, failure_rate_pct=15, max_retries=3, seed=7)
    assert r1 == r2
    assert r1["published_count"] + r1["dlq_count"] + r1["remaining_backlog"] == 40
    assert r1["polls_executed"] >= 4


def test_evaluate_watermark_lag_percentiles() -> None:
    events = [
        {"event_time": "2026-06-25T10:00:00Z", "arrival_time": "2026-06-25T10:00:10Z"},
        {"event_time": "2026-06-25T10:01:00Z", "arrival_time": "2026-06-25T10:01:20Z"},
        {"event_time": "2026-06-25T10:00:30Z", "arrival_time": "2026-06-25T10:02:30Z"},
    ]
    res = evaluate_watermark_lag(events, target_capture_pct=95.0)
    assert res["out_of_order_count"] == 1
    assert res["max_lag_seconds"] == 120.0
    assert res["recommended_allowed_lateness_seconds"] >= 20.0


def test_plan_dlq_replay_filters_poison_and_orders() -> None:
    dlq = [
        {"event_id": "d2", "event_time": "2026-06-25T10:05:00Z", "error_code": "timeout", "attempts": 2},
        {"event_id": "d1", "event_time": "2026-06-25T10:01:00Z", "error_code": "http_503", "attempts": 1},
        {"event_id": "d3", "event_time": "2026-06-25T10:02:00Z", "error_code": "schema_invalid", "attempts": 1},
        {"event_id": "d4", "event_time": "2026-06-25T10:03:00Z", "error_code": "timeout", "attempts": 5},
    ]
    plan = plan_dlq_replay(dlq, batch_size=1, max_attempts=5)
    assert plan["eligible_for_replay"] == 2
    assert plan["quarantined_count"] == 2
    assert plan["batch_count"] == 2
    assert plan["batches"][0][0]["event_id"] == "d1"
    assert plan["batches"][1][0]["event_id"] == "d2"


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="event_id"):
        simulate_dedup_stream([{"event_id": "", "event_time": "2026-06-25T10:00:00Z"}])
    with pytest.raises(ValueError, match="failure_rate_pct"):
        simulate_outbox_relay(failure_rate_pct=150)


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("simulate_outbox_relay", {"pending_events": 10, "batch_size": 5, "failure_rate_pct": 0})
    assert out["ok"] is True
    assert out["result"]["drained"] is True
    assert out["result"]["published_count"] == 10

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4


def test_empty_stream_handled_gracefully() -> None:
    res = simulate_dedup_stream([])
    assert res["total_events"] == 0
    assert res["watermark"] is None
    lag = evaluate_watermark_lag([])
    assert lag["max_lag_seconds"] == 0.0
