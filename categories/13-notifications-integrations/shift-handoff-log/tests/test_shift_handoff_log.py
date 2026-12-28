"""Unit tests for shift-handoff-log."""

from __future__ import annotations

import json

import pytest

from src.shift_handoff_log import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_handoff_packet,
    detect_expiring_silences,
    handle_tool_call,
    main,
    render_handoff_markdown,
    score_handoff_continuity,
)


def _base_kwargs() -> dict[str, object]:
    return {
        "team": "Platform SRE",
        "outgoing": "alice",
        "incoming": "bob",
        "shift_start": "2026-06-22T08:00:00Z",
        "shift_end": "2026-06-22T16:00:00Z",
    }


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-shift-handoff-log"
    assert [t["name"] for t in TOOL_SPEC] == [
        "build_handoff_packet",
        "detect_expiring_silences",
        "score_handoff_continuity",
        "render_handoff_markdown",
    ]


def test_detect_expiring_silences_classifies_properly() -> None:
    res = detect_expiring_silences(
        shift_start="2026-06-22T08:00:00Z",
        shift_end="2026-06-22T16:00:00Z",
        silences=[
            {"id": "SIL-1", "ends_at": "2026-06-22T07:00:00Z", "reason": "old"},
            {"id": "SIL-2", "ends_at": "2026-06-22T09:30:00Z", "reason": "canary deploy", "owner": "alice"},
            {"id": "SIL-3", "ends_at": "2026-06-23T10:00:00Z", "reason": "long migration", "owner": "ops"},
        ],
        maintenance_windows=[
            {"id": "MW-1", "ends_at": "2026-06-22T16:30:00Z", "reason": "db vacuum", "owner": "dba"},
        ],
        buffer_minutes=60,
    )
    assert res["already_expired_count"] == 1
    assert res["expiring_count"] == 2
    assert res["active_beyond_shift_count"] == 1
    assert res["expiring_items"][0]["id"] == "SIL-2"
    assert res["expiring_items"][0]["urgency"] == "high"


def test_build_handoff_packet_checklist_and_sorting() -> None:
    pkt = build_handoff_packet(
        **_base_kwargs(),
        incidents=[
            {"id": "INC-20", "title": "Minor delay", "severity": "SEV3", "owner": "alice", "next_step": "watch"},
            {"id": "INC-10", "title": "Checkout 5xx", "severity": "SEV1", "owner": "alice", "next_step": "rollback"},
        ],
        alerts=[{"rule": "queue_depth", "service": "jobs", "acknowledged": False}],
        silences=[{"id": "SIL-9", "ends_at": "2026-06-22T10:00:00Z", "reason": "patch", "owner": "alice"}],
        notes=["Canary frozen until 14:00Z"],
    )
    assert pkt["handoff_id"].startswith("HO-")
    assert pkt["duration_hours"] == 8.0
    assert pkt["incidents"][0]["id"] == "INC-10"
    assert pkt["open_incident_count"] == 2
    assert pkt["unacked_alert_count"] == 1
    assert pkt["expiring_silence_count"] == 1
    assert pkt["checklist"][0]["priority"] == "P0"


def test_score_handoff_continuity_ready_and_blocked() -> None:
    ready = score_handoff_continuity(
        **_base_kwargs(),
        incidents=[
            {
                "id": "INC-1",
                "title": "API slow",
                "severity": "SEV2",
                "owner": "alice",
                "next_step": "monitor pool",
                "last_updated": "2026-06-22T07:50:00Z",
            }
        ],
        alerts=[{"rule": "ok_alert", "acknowledged": True}],
    )
    assert ready["readiness"] == "ready"
    assert ready["continuity_score"] == 100

    blocked = score_handoff_continuity(
        team="Platform SRE",
        outgoing="alice",
        incoming="alice",
        shift_start="2026-06-22T08:00:00Z",
        shift_end="2026-06-22T16:00:00Z",
        incidents=[{"id": "INC-2", "title": "Outage", "severity": "SEV1"}],
        alerts=[{"rule": "a1", "acknowledged": False}, {"rule": "a2", "acknowledged": False}],
    )
    assert blocked["readiness"] == "blocked"
    assert blocked["gap_count"] >= 4


def test_render_handoff_markdown_contains_sections() -> None:
    out = render_handoff_markdown(
        **_base_kwargs(),
        incidents=[{"id": "INC-5", "title": "DNS flap", "severity": "SEV2", "owner": "alice", "next_step": "check TTL"}],
        notes=["Contact networking if flap recurs"],
    )
    md = out["markdown"]
    assert "# Shift Handoff:" in md
    assert "Platform SRE" in md
    assert "[INC-5](https://status.example.test/incidents/inc-5)" in md
    assert "## Incoming Shift Checklist" in md
    assert "Contact networking if flap recurs" in md


def test_invalid_shift_bounds_raise() -> None:
    with pytest.raises(ValueError, match="shift_end"):
        build_handoff_packet(
            outgoing="alice",
            incoming="bob",
            shift_start="2026-06-22T16:00:00Z",
            shift_end="2026-06-22T08:00:00Z",
        )


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("build_handoff_packet", _base_kwargs())
    assert out["ok"] is True
    assert out["result"]["team"] == "Platform SRE"

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4


def test_missing_engineer_rejected() -> None:
    with pytest.raises(ValueError, match="outgoing and incoming"):
        build_handoff_packet(
            outgoing="",
            incoming="bob",
            shift_start="2026-06-22T08:00:00Z",
            shift_end="2026-06-22T16:00:00Z",
        )
