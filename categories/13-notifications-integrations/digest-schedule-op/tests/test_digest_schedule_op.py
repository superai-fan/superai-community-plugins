"""Unit tests for digest-schedule-op."""

from __future__ import annotations

import json

import pytest

from src.digest_schedule_op import (
    PLUGIN_ID,
    TOOL_SPEC,
    evaluate_quiet_hour_coverage,
    handle_tool_call,
    main,
    recommend_digest_cadence,
    schedule_digest_batches,
    simulate_volume_caps,
)


def _sample_notifications() -> list[dict[str, str]]:
    return [
        {"id": "n1", "user": "alice", "timestamp": "2026-06-28T23:10:00Z", "urgency": "normal", "title": "PR merged"},
        {"id": "n2", "user": "alice", "timestamp": "2026-06-29T01:20:00Z", "urgency": "low", "title": "Issue commented"},
        {"id": "n3", "user": "alice", "timestamp": "2026-06-29T02:00:00Z", "urgency": "critical", "title": "SEV1 outage"},
        {"id": "n4", "user": "bob", "timestamp": "2026-06-29T10:00:00Z", "urgency": "normal", "title": "Deploy ok"},
    ]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-digest-schedule-op"
    assert [t["name"] for t in TOOL_SPEC] == [
        "schedule_digest_batches",
        "simulate_volume_caps",
        "evaluate_quiet_hour_coverage",
        "recommend_digest_cadence",
    ]


def test_schedule_digest_batches_defers_quiet_and_bypasses_critical() -> None:
    res = schedule_digest_batches(
        _sample_notifications(),
        user_prefs={"alice": {"tz_offset_hours": 0, "quiet_hours": [22, 8], "digest_hours": [9, 17]}},
    )
    assert res["immediate_count"] == 1
    assert res["immediate"][0]["id"] == "n3"
    assert res["immediate"][0]["reason"] == "urgency_bypass_quiet"
    assert res["digest_batch_count"] == 2
    assert res["interruption_reduction_pct"] == 25.0
    alice_batch = next(b for b in res["batches"] if b["user"] == "alice")
    assert alice_batch["deliver_at"] == "2026-06-29T09:00:00Z"
    assert alice_batch["quiet_deferred_count"] == 2


def test_simulate_volume_caps_preserves_critical() -> None:
    ntfs = [
        {"id": "a", "user": "alice", "timestamp": "2026-06-29T10:00:00Z", "urgency": "low"},
        {"id": "b", "user": "alice", "timestamp": "2026-06-29T10:05:00Z", "urgency": "high"},
        {"id": "c", "user": "alice", "timestamp": "2026-06-29T10:10:00Z", "urgency": "normal"},
        {"id": "d", "user": "alice", "timestamp": "2026-06-29T10:15:00Z", "urgency": "critical"},
    ]
    res = simulate_volume_caps(ntfs, daily_cap=2, critical_exempt=True)
    assert res["delivered_count"] == 3
    assert res["deferred_count"] == 1
    assert res["critical_exempt_count"] == 1
    assert res["user_days"][0]["deferred_ids"] == ["a"]


def test_evaluate_quiet_hour_coverage_timezone_aware() -> None:
    res = evaluate_quiet_hour_coverage(
        [{"id": "n1", "user": "alice", "timestamp": "2026-06-29T15:00:00Z", "urgency": "normal"}],
        user_prefs={"alice": {"tz_offset_hours": 8, "quiet_hours": [22, 8]}},
    )
    assert res["quiet_hour_arrivals"] == 1
    assert res["quiet_suppressed_count"] == 1


def test_recommend_digest_cadence_tiers() -> None:
    heavy = [
        {"id": f"h{i}", "user": "alice", "timestamp": "2026-06-29T10:00:00Z", "urgency": "normal"}
        for i in range(25)
    ]
    assert recommend_digest_cadence(heavy)["recommended_cadence"] == "twice_daily"
    assert recommend_digest_cadence(_sample_notifications())["recommended_cadence"] == "daily_morning"


def test_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError, match="daily_cap"):
        simulate_volume_caps([], daily_cap=0)
    with pytest.raises(ValueError, match="default_quiet_hours"):
        schedule_digest_batches([], default_quiet_hours=[25, 8])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("evaluate_quiet_hour_coverage", {"notifications": _sample_notifications()})
    assert out["ok"] is True
    assert out["result"]["total_notifications"] == 4

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4


def test_empty_notifications_handled() -> None:
    res = schedule_digest_batches([])
    assert res["input_notification_count"] == 0
    assert res["interruption_reduction_pct"] == 0.0
