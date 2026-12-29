"""Unit tests for webhook-replay-log."""

from __future__ import annotations

import json

import pytest

from src.webhook_replay_log import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_idempotency_safety,
    build_replay_manifest,
    filter_failed_events,
    handle_tool_call,
    main,
    plan_replay_batches,
)


def _sample_events() -> list[dict[str, object]]:
    return [
        {"event_id": "e1", "idempotency_key": "k1", "ordering_key": "ord-1", "status_code": 503, "event_type": "order.paid", "timestamp": "2026-06-29T08:00:00Z"},
        {"event_id": "e1-retry", "idempotency_key": "k1", "ordering_key": "ord-1", "status_code": 502, "event_type": "order.paid", "timestamp": "2026-06-29T08:05:00Z"},
        {"event_id": "e2", "idempotency_key": "k2", "ordering_key": "ord-1", "status_code": 504, "event_type": "order.shipped", "timestamp": "2026-06-29T08:10:00Z"},
        {"event_id": "e3", "idempotency_key": "k3", "ordering_key": "ord-2", "status_code": 400, "event_type": "bad.payload", "timestamp": "2026-06-29T08:15:00Z"},
        {"event_id": "e4", "idempotency_key": "k4", "ordering_key": "ord-2", "status_code": 503, "event_type": "order.paid", "timestamp": "2026-06-27T08:00:00Z"},
    ]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-webhook-replay-log"
    assert [t["name"] for t in TOOL_SPEC] == [
        "filter_failed_events",
        "plan_replay_batches",
        "audit_idempotency_safety",
        "build_replay_manifest",
    ]


def test_filter_failed_events_dedups_and_excludes_permanent() -> None:
    res = filter_failed_events(_sample_events(), exclude_permanent=True)
    assert res["excluded_permanent"] == 1
    assert res["duplicates_removed"] == 1
    assert res["eligible_count"] == 3
    kept_k1 = next(e for e in res["events"] if e["idempotency_key"] == "k1")
    assert kept_k1["event_id"] == "e1-retry"


def test_plan_replay_batches_preserves_ordering() -> None:
    filtered = filter_failed_events(_sample_events())["events"]
    plan = plan_replay_batches(filtered, replay_start="2026-06-29T10:00:00Z", batch_size=2, interval_seconds=60)
    assert plan["batch_count"] == 2
    assert plan["estimated_duration_seconds"] == 60.0
    assert plan["batches"][1]["scheduled_at"] == "2026-06-29T10:01:00Z"


def test_audit_idempotency_safety_flags_expired() -> None:
    filtered = filter_failed_events(_sample_events())["events"]
    res = audit_idempotency_safety(filtered, replay_start="2026-06-29T10:00:00Z", idempotency_ttl_seconds=86400)
    assert res["all_safe"] is False
    assert res["expired_risk_count"] == 1
    assert res["expired_risk_events"][0]["event_id"] == "e4"


def test_build_replay_manifest_checksum() -> None:
    m1 = build_replay_manifest(_sample_events(), replay_start="2026-06-29T10:00:00Z", batch_size=2)
    m2 = build_replay_manifest(_sample_events(), replay_start="2026-06-29T10:00:00Z", batch_size=2)
    assert m1["manifest_sha256"] == m2["manifest_sha256"]
    assert len(m1["manifest_sha256"]) == 64
    assert m1["filtering"]["eligible_count"] == 3


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="batch_size"):
        plan_replay_batches([], replay_start="2026-06-29T10:00:00Z", batch_size=0)
    with pytest.raises(ValueError, match="positive"):
        audit_idempotency_safety([], replay_start="2026-06-29T10:00:00Z", idempotency_ttl_seconds=0)


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("filter_failed_events", {"events": _sample_events()})
    assert out["ok"] is True
    assert out["result"]["eligible_count"] == 3

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4


def test_empty_events_manifest() -> None:
    res = build_replay_manifest([], replay_start="2026-06-29T10:00:00Z")
    assert res["plan"]["batch_count"] == 0
    assert res["idempotency_audit"]["all_safe"] is True
