"""Unit tests for mobile-push-dedup."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_collapse_keys,
    compute_fanout_savings,
    handle_tool_call,
    main,
    rank_active_devices,
    simulate_push_fanout,
)


def _devices() -> list[dict]:
    return [
        {"device_id": "phone", "platform": "ios", "foreground": True, "last_seen_min_ago": 0, "dnd": False},
        {"device_id": "tablet", "platform": "android", "foreground": False, "last_seen_min_ago": 30, "dnd": True},
        {"device_id": "old-pad", "platform": "ios", "foreground": False, "last_seen_min_ago": 600, "dnd": False},
    ]


def _events() -> list[dict]:
    return [
        {"event_id": "e1", "collapse_key": "inbox-sync", "priority": "normal"},
        {"event_id": "e2", "collapse_key": "inbox-sync", "priority": "normal"},
        {"event_id": "e3", "collapse_key": "msg-7", "already_read": True},
    ]


def test_rank_active_devices_prefers_foreground() -> None:
    res = rank_active_devices(_devices())
    assert res["plugin_id"] == PLUGIN_ID
    assert res["primary_device_id"] == "phone"
    assert res["ranked_devices"][0]["priority_score"] > res["ranked_devices"][1]["priority_score"]


def test_simulate_push_fanout_collapses_and_suppresses() -> None:
    res = simulate_push_fanout(_devices(), _events(), max_inactive_min=120)
    assert res["naive_broadcast_count"] == 9
    assert res["delivered_count"] == 1
    assert res["counts"]["collapsed_replaced"] == 1
    assert res["counts"]["suppressed_already_read"] == 3
    assert res["counts"]["deferred_dnd"] == 2
    assert res["counts"]["suppressed_inactive"] == 2


def test_urgent_event_bypasses_dnd_and_inactive() -> None:
    res = simulate_push_fanout(_devices(), [{"event_id": "sec", "collapse_key": "otp", "priority": "high"}])
    assert res["delivered_count"] == 3


def test_audit_collapse_keys_flags_missing_generic_and_ttl() -> None:
    templates = [
        {"id": "t1", "replaceable": True, "collapse_key": "", "ttl_s": 3600},
        {"id": "t2", "replaceable": True, "collapse_key": "default", "ttl_s": 999999},
        {"id": "t3", "replaceable": True, "collapse_key": "thread-{id}", "ttl_s": 1800},
    ]
    res = audit_collapse_keys(templates, max_ttl_s=86400)
    assert res["status"] == "fail"
    codes = {f["code"] for f in res["findings"]}
    assert {"PSH-001", "PSH-002", "PSH-003"}.issubset(codes)


def test_compute_fanout_savings_active_only_lower() -> None:
    res = compute_fanout_savings(_devices(), _events())
    assert res["dedup_reduction_pct"] > 50.0
    assert res["active_only_delivered_count"] <= res["dedup_delivered_count"]


def test_audit_collapse_keys_clean_pass() -> None:
    res = audit_collapse_keys([{"id": "ok", "replaceable": True, "collapse_key": "chat-room-1", "ttl_s": 600}])
    assert res["status"] == "pass"


def test_validation_errors() -> None:
    with pytest.raises(ValueError):
        rank_active_devices([{"platform": "ios"}])
    with pytest.raises(ValueError):
        audit_collapse_keys([], max_ttl_s=0)


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})
    out = handle_tool_call("rank_active_devices", {"devices": _devices()})
    assert out["primary_device_id"] == "phone"

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
