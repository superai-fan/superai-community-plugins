"""Unit tests for usage-meter-agg."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    aggregate_meter_events,
    close_billing_window,
    detect_duplicate_and_late,
    handle_tool_call,
    rollup_period_summary,
)
from src.usage_meter_agg import main


def _events() -> list[dict]:
    return [
        {"idempotency_key": "k1", "customer_id": "c1", "metric": "tokens", "value": 100, "timestamp": "2026-12-02T10:05:00Z"},
        {"idempotency_key": "k1", "customer_id": "c1", "metric": "tokens", "value": 100, "timestamp": "2026-12-02T10:05:00Z"},
        {"idempotency_key": "k2", "customer_id": "c1", "metric": "tokens", "value": 250, "timestamp": "2026-12-02T10:40:00Z"},
        {"idempotency_key": "k3", "customer_id": "c1", "metric": "tokens", "value": 50, "timestamp": "2026-11-28T00:00:00Z"},
    ]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-usage-meter-agg"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "aggregate_meter_events",
        "detect_duplicate_and_late",
        "rollup_period_summary",
        "close_billing_window",
    }


def test_aggregate_sum_dedup_and_late_drop():
    res = aggregate_meter_events(
        _events(),
        aggregation="sum",
        granularity="hour",
        watermark_timestamp="2026-12-02T12:00:00Z",
        allowed_lateness_hours=24,
    )
    assert res["duplicates_dropped"] == 1
    assert res["late_dropped"] == 1
    assert res["buckets"][0]["value"] == pytest.approx(350.0)


def test_aggregate_max_last_and_unique():
    evs = [
        {"idempotency_key": "u1", "customer_id": "c1", "metric": "seats", "value": 5, "distinct_id": "alice", "timestamp": "2026-12-02T10:00:00Z"},
        {"idempotency_key": "u2", "customer_id": "c1", "metric": "seats", "value": 9, "distinct_id": "alice", "timestamp": "2026-12-02T10:15:00Z"},
        {"idempotency_key": "u3", "customer_id": "c1", "metric": "seats", "value": 7, "distinct_id": "bob", "timestamp": "2026-12-02T10:30:00Z"},
    ]
    assert aggregate_meter_events(evs, aggregation="max")["buckets"][0]["value"] == pytest.approx(9.0)
    assert aggregate_meter_events(evs, aggregation="last")["buckets"][0]["value"] == pytest.approx(7.0)
    assert aggregate_meter_events(evs, aggregation="unique_count")["buckets"][0]["value"] == pytest.approx(2.0)


def test_detect_duplicate_and_late():
    audit = detect_duplicate_and_late(
        _events() + [{"bad": True}],
        watermark_timestamp="2026-12-02T12:00:00Z",
        allowed_lateness_hours=24,
    )
    assert audit["duplicate_count"] == 1
    assert audit["late_count"] == 1
    assert audit["invalid_count"] == 1


def test_rollup_period_summary():
    buckets = [
        {"customer_id": "c1", "metric": "tokens", "value": 100},
        {"customer_id": "c1", "metric": "tokens", "value": 250},
    ]
    assert rollup_period_summary(buckets, mode="sum")["summary"][0]["total_value"] == pytest.approx(350.0)
    assert rollup_period_summary(buckets, mode="max")["summary"][0]["total_value"] == pytest.approx(250.0)


def test_close_billing_window_deterministic_checksum():
    s1 = handle_tool_call("close_billing_window", {"period_id": "2026-12", "events": _events()[:3]})
    s2 = close_billing_window("2026-12", _events()[:3])
    assert s1["sealed"] is True
    assert s1["checksum_sha256"] == s2["checksum_sha256"]
    assert len(s1["checksum_sha256"]) == 64


def test_day_granularity_groups_hours():
    evs = [
        {"customer_id": "c1", "metric": "req", "value": 10, "timestamp": "2026-12-02T01:00:00Z"},
        {"customer_id": "c1", "metric": "req", "value": 20, "timestamp": "2026-12-02T23:00:00Z"},
    ]
    res = aggregate_meter_events(evs, granularity="day")
    assert res["bucket_count"] == 1
    assert res["buckets"][0]["value"] == pytest.approx(30.0)


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        aggregate_meter_events([])
    with pytest.raises(ValueError):
        aggregate_meter_events(_events(), aggregation="median")
    with pytest.raises(ValueError):
        rollup_period_summary([])
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
