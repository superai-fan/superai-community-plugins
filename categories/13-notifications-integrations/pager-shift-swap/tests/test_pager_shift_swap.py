"""Unit tests for superai-pager-shift-swap."""

from __future__ import annotations

import pytest

from src.pager_shift_swap import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_schedule_coverage,
    check_timezone_ergonomics,
    handle_tool_call,
    main,
    suggest_swap_candidates,
    validate_shift_swap,
)


def _sample_shifts():
    return [
        {"id": "s1", "owner": "alice", "layer": "primary", "start": "2026-10-05T00:00:00Z", "end": "2026-10-05T12:00:00Z"},
        {"id": "s2", "owner": "bob", "layer": "primary", "start": "2026-10-05T12:00:00Z", "end": "2026-10-06T00:00:00Z"},
        {"id": "s3", "owner": "alice", "layer": "secondary", "start": "2026-10-05T12:00:00Z", "end": "2026-10-06T00:00:00Z"},
    ]


def test_validate_shift_swap_approved():
    res = validate_shift_swap(_sample_shifts(), "s2", "carol", min_rest_hours=8, max_consecutive_hours=24)
    assert res["approved"] is True
    assert res["violations"] == []


def test_validate_shift_swap_blocks_collision():
    res = validate_shift_swap(_sample_shifts(), "s2", "alice")
    assert res["approved"] is False
    assert any(v["code"] == "cross_layer_collision" for v in res["violations"])


def test_validate_shift_swap_detects_fatigue_cap():
    shifts = [
        {"id": "a", "owner": "bob", "layer": "primary", "start": "2026-10-05T00:00:00Z", "end": "2026-10-05T16:00:00Z"},
        {"id": "b", "owner": "alice", "layer": "primary", "start": "2026-10-05T16:00:00Z", "end": "2026-10-06T08:00:00Z"},
    ]
    res = validate_shift_swap(shifts, "b", "bob", min_rest_hours=8, max_consecutive_hours=24)
    assert res["approved"] is False
    assert any(v["code"] == "fatigue_consecutive_cap" for v in res["violations"])


def test_audit_schedule_coverage_gap_and_overlap():
    shifts = [
        {"id": "s1", "owner": "alice", "layer": "primary", "start": "2026-10-05T00:00:00Z", "end": "2026-10-05T08:00:00Z"},
        {"id": "s2", "owner": "bob", "layer": "primary", "start": "2026-10-05T12:00:00Z", "end": "2026-10-05T20:00:00Z"},
        {"id": "s3", "owner": "carol", "layer": "primary", "start": "2026-10-05T18:00:00Z", "end": "2026-10-06T00:00:00Z"},
    ]
    cov = audit_schedule_coverage(shifts, layer="primary")
    assert cov["coverage_complete"] is False
    assert cov["gaps"][0]["gap_hours"] == 4.0
    assert cov["overlaps"][0]["overlap_hours"] == 2.0


def test_check_timezone_ergonomics():
    day = check_timezone_ergonomics("2026-10-05T01:00:00Z", "2026-10-05T09:00:00Z", utc_offset_hours=8)
    assert day["rating"] == "comfortable"
    assert day["awake_share_pct"] == 100.0

    night = check_timezone_ergonomics("2026-10-05T02:00:00Z", "2026-10-05T10:00:00Z", utc_offset_hours=-5)
    assert night["rating"] == "night_heavy"


def test_suggest_swap_candidates_prefers_eligible_low_load():
    res = suggest_swap_candidates(
        _sample_shifts(),
        shift_id="s2",
        pool=["alice", "bob", "carol", "dave"],
        owner_offsets={"carol": 0, "dave": 8},
    )
    assert res["eligible_count"] == 2
    assert res["candidates"][0]["candidate"] in ("carol", "dave")
    assert res["candidates"][-1]["candidate"] == "alice"
    assert res["candidates"][-1]["eligible"] is False


def test_validation_errors():
    with pytest.raises(ValueError):
        audit_schedule_coverage([])
    with pytest.raises(ValueError):
        validate_shift_swap(_sample_shifts(), "missing", "carol")
    with pytest.raises(ValueError):
        check_timezone_ergonomics("2026-10-05T00:00:00Z", "2026-10-05T01:00:00Z", utc_offset_hours=20)


def test_dispatch_and_cli(capsys):
    assert PLUGIN_ID == "superai-pager-shift-swap"
    assert len(TOOL_SPEC) == 4
    ok = handle_tool_call("audit_schedule_coverage", {"shifts": _sample_shifts()})
    assert ok["ok"] is True
    assert handle_tool_call("unknown", {})["ok"] is False
    assert main(["--list-tools"]) == 0
    assert PLUGIN_ID in capsys.readouterr().out
