"""Unit tests for podcast-sched-op plugin."""

from __future__ import annotations

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_buffer_runway,
    build_publish_schedule,
    find_pipeline_bottlenecks,
    handle_tool_call,
    simulate_holiday_slip,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-podcast-sched-op"
    assert {t["name"] for t in TOOL_SPEC} == {
        "build_publish_schedule",
        "audit_buffer_runway",
        "simulate_holiday_slip",
        "find_pipeline_bottlenecks",
    }


def test_build_publish_schedule_weekly_milestones() -> None:
    plan = build_publish_schedule("2026-07-06", episode_count=4, cadence="weekly", start_episode=10)
    assert plan["episode_count"] == 4
    assert plan["first_publish_date"] == "2026-07-06"
    assert plan["last_publish_date"] == "2026-07-27"
    assert plan["schedule"][0]["record_date"] == "2026-06-26"
    assert "| #10 |" in plan["markdown"]


def test_audit_buffer_runway_healthy_and_critical() -> None:
    healthy = audit_buffer_runway(banked_episodes=6, produce_per_month=5.0, cadence="weekly")
    assert healthy["risk_level"] == "healthy"
    assert healthy["runway_months_until_empty"] is None

    critical = audit_buffer_runway(
        banked_episodes=2,
        produce_per_month=2.0,
        cadence="weekly",
        as_of_date="2026-07-01",
    )
    assert critical["risk_level"] == "critical"
    assert critical["projected_exhaustion_date"] is not None
    assert critical["batch_to_record"] == 2


def test_simulate_holiday_slip_shift_after() -> None:
    dates = ["2026-12-21", "2026-12-28", "2027-01-04"]
    blackouts = ["2026-12-28", "2026-12-29"]
    res = simulate_holiday_slip(dates, blackouts, strategy="shift_after")
    assert res["collision_count"] == 1
    assert res["adjusted_dates"][1]["adjusted_date"] == "2026-12-30"
    assert res["adjusted_dates"][2]["status"] == "on_schedule"


def test_simulate_holiday_slip_skip_slot() -> None:
    dates = ["2026-12-21", "2026-12-28", "2027-01-04"]
    res = simulate_holiday_slip(dates, ["2026-12-28"], strategy="skip_slot", cadence="weekly")
    assert res["total_schedule_slip_days"] == 7
    assert res["adjusted_dates"][1]["adjusted_date"] == "2027-01-04"
    assert res["adjusted_dates"][2]["adjusted_date"] == "2027-01-11"


def test_find_pipeline_bottlenecks_identifies_slowest() -> None:
    episodes = [
        {"episode": "ep1", "stages": {"record": 2, "edit": 6, "qa": 1}},
        {"episode": "ep2", "stages": {"record": 3, "edit": 8, "qa": 2}},
    ]
    res = find_pipeline_bottlenecks(episodes)
    assert res["bottleneck_stage"] == "edit"
    assert res["breach_count"] == 2


def test_build_biweekly_schedule() -> None:
    plan = build_publish_schedule("2026-08-01", episode_count=3, cadence="biweekly")
    assert plan["last_publish_date"] == "2026-08-29"


def test_handle_tool_call_and_errors() -> None:
    out = handle_tool_call("audit_buffer_runway", {"banked_episodes": 4, "produce_per_month": 4.5})
    assert out["risk_level"] == "healthy"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="Unsupported cadence"):
        build_publish_schedule("2026-07-01", cadence="daily")
    with pytest.raises(ValueError, match="non-empty"):
        find_pipeline_bottlenecks([])
