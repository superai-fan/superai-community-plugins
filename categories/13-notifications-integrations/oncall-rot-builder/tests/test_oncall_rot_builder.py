"""Unit tests for oncall-rot-builder."""

from __future__ import annotations

import json

import pytest

from src.oncall_rot_builder import (
    PLUGIN_ID,
    TOOL_SPEC,
    apply_rotation_overrides,
    export_rotation_ics,
    generate_rotation_schedule,
    handle_tool_call,
    main,
    score_rotation_fairness,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-oncall-rot-builder"
    assert [t["name"] for t in TOOL_SPEC] == [
        "generate_rotation_schedule",
        "apply_rotation_overrides",
        "score_rotation_fairness",
        "export_rotation_ics",
    ]


def test_generate_weekly_rotation_with_holidays() -> None:
    sched = generate_rotation_schedule(
        members=["alice", "bob", "carol", "dave"],
        start_date="2026-07-06",
        weeks=4,
        mode="weekly",
        holidays=["2026-07-08"],
    )
    assert sched["shift_count"] == 4
    assert sched["shifts"][0]["primary"] == "alice"
    assert sched["shifts"][0]["secondary"] == "bob"
    assert sched["shifts"][0]["holiday_days"] == 1
    assert sched["shifts"][0]["weekend_days"] == 2


def test_generate_daily_and_follow_the_sun() -> None:
    daily = generate_rotation_schedule(["a", "b"], "2026-07-06", weeks=1, mode="daily")
    assert daily["shift_count"] == 7

    fts = generate_rotation_schedule(["a", "b", "c"], "2026-07-06", weeks=1, mode="follow_the_sun")
    assert fts["shift_count"] == 21
    assert {s["region"] for s in fts["shifts"]} == {"APAC", "EMEA", "AMER"}


def test_apply_overrides_and_detect_ooo_conflict() -> None:
    sched = generate_rotation_schedule(["alice", "bob", "carol"], "2026-07-06", weeks=2, mode="weekly")
    res = apply_rotation_overrides(
        shifts=sched["shifts"],
        overrides=[{"shift_id": "SH-001", "role": "primary", "replacement": "carol", "reason": "swap"}],
        ooo_windows=[{"member": "bob", "start": "2026-07-07", "end": "2026-07-10"}],
    )
    assert res["overrides_applied"] == 1
    assert res["shifts"][0]["primary"] == "carol"
    assert res["conflict_count"] == 1
    assert res["conflicts"][0]["type"] == "ooo_conflict"
    assert res["conflicts"][0]["member"] == "bob"


def test_score_rotation_fairness_balanced_vs_skewed() -> None:
    balanced = generate_rotation_schedule(["a", "b"], "2026-07-06", weeks=4, mode="weekly")
    fb = score_rotation_fairness(balanced["shifts"])
    assert fb["equity_score"] == 100.0
    assert fb["fairness_tier"] == "balanced"

    skewed = [
        {"shift_id": "S1", "start": "2026-07-06T00:00:00Z", "end": "2026-07-13T00:00:00Z", "primary": "a", "hours": 168},
        {"shift_id": "S2", "start": "2026-07-13T00:00:00Z", "end": "2026-07-20T00:00:00Z", "primary": "a", "hours": 168},
        {"shift_id": "S3", "start": "2026-07-20T00:00:00Z", "end": "2026-07-21T00:00:00Z", "primary": "b", "hours": 24},
    ]
    fs = score_rotation_fairness(skewed)
    assert fs["fairness_tier"] == "imbalanced"


def test_export_rotation_ics() -> None:
    sched = generate_rotation_schedule(["alice", "bob"], "2026-07-06", weeks=2, mode="weekly")
    out = export_rotation_ics(sched["shifts"], calendar_name="Core SRE")
    assert out["event_count"] == 2
    assert "BEGIN:VCALENDAR" in out["ics"]
    assert "SUMMARY:On-Call (global): alice / backup: bob" in out["ics"]
    assert "@example.test" in out["ics"]


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        generate_rotation_schedule([], "2026-07-06")
    with pytest.raises(ValueError, match="Unsupported mode"):
        generate_rotation_schedule(["a"], "2026-07-06", mode="monthly")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("generate_rotation_schedule", {"members": ["a", "b"], "start_date": "2026-07-06", "weeks": 2})
    assert out["ok"] is True
    assert out["result"]["shift_count"] == 2

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
