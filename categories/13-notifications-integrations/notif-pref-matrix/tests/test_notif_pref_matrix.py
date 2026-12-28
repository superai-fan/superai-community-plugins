"""Unit tests for notif-pref-matrix."""

from __future__ import annotations

import json

import pytest

from src.notif_pref_matrix import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_preference_matrix,
    build_unsubscribe_receipt,
    handle_tool_call,
    main,
    resolve_delivery_channels,
    summarize_channel_reach,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-notif-pref-matrix"
    assert [t["name"] for t in TOOL_SPEC] == [
        "resolve_delivery_channels",
        "audit_preference_matrix",
        "build_unsubscribe_receipt",
        "summarize_channel_reach",
    ]


def test_mandatory_event_overrides_unsubscribe_and_quiet_hours() -> None:
    res = resolve_delivery_channels(
        event_type="security_alert",
        preferences={"global_unsubscribe": True, "quiet_hours": [22, 8]},
        timestamp="2026-06-30T02:00:00Z",
    )
    assert res["is_mandatory"] is True
    assert res["delivery_mode"] == "immediate_mandatory"
    assert res["effective_channels"] == ["email", "push"]
    assert "mandatory_override_global_unsubscribe" in res["reasons"]


def test_quiet_hours_and_digest_fallback() -> None:
    res = resolve_delivery_channels(
        event_type="incident_update",
        preferences={
            "tz_offset_hours": 0,
            "quiet_hours": [22, 8],
            "digest_fallback": True,
            "channels": {"incident_update": {"email": False, "in_app": False, "push": True}},
        },
        timestamp="2026-06-30T03:00:00Z",
    )
    assert res["delivery_mode"] == "digest_fallback"
    assert res["effective_channels"] == ["digest"]
    assert "push" in res["suppressed_channels"]


def test_audit_preference_matrix_flags_invalid_and_mandatory_optout() -> None:
    res = audit_preference_matrix(
        {
            "global_unsubscribe": True,
            "quiet_hours": [22, 8],
            "channels": {
                "security_alert": {"email": False},
                "marketing": {"fax": True},
            },
        }
    )
    assert res["valid"] is False
    assert any("unsupported channel" in e for e in res["errors"])
    assert any("mandatory event" in w for w in res["warnings"])


def test_build_unsubscribe_receipt_protects_mandatory() -> None:
    blocked = build_unsubscribe_receipt("u-1", scope="event", event_type="security_alert")
    assert blocked["accepted"] is False
    assert "mandatory_event_locked" in blocked["reason"]

    ok = build_unsubscribe_receipt("u-1", scope="event", event_type="marketing", channel="email")
    assert ok["accepted"] is True
    assert len(ok["undo_token"]) == 16


def test_summarize_channel_reach() -> None:
    cohort = [
        {"preferences": {}},
        {"preferences": {"global_unsubscribe": True}},
        {"preferences": {"channels": {"product_digest": {"email": False}}, "digest_fallback": True}},
    ]
    res = summarize_channel_reach("product_digest", cohort)
    assert res["cohort_size"] == 3
    assert res["reachable_count"] == 2
    assert res["mode_counts"]["suppressed"] == 1
    assert res["mode_counts"]["digest_fallback"] == 1


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="Unsupported scope"):
        build_unsubscribe_receipt("u-1", scope="universe")
    with pytest.raises(ValueError, match="Unsupported channel"):
        build_unsubscribe_receipt("u-1", channel="carrier_pigeon")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("resolve_delivery_channels", {"event_type": "marketing", "preferences": {"global_unsubscribe": True}})
    assert out["ok"] is True
    assert out["result"]["delivery_mode"] == "suppressed"

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
