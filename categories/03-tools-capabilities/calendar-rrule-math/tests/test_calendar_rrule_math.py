"""Tests for superai-calendar-rrule-math."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

PLUGIN_DIR = Path(__file__).resolve().parent.parent


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_DIR / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id",
        "slug",
        "name_en",
        "name_zh",
        "version",
        "category",
        "execution_mode",
        "compat",
        "license",
        "intent_tags",
        "summary_en",
        "summary_zh",
        "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-calendar-rrule-math"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/calendar-rrule-math")
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 5


def test_date_to_jdn_roundtrip_and_leap() -> None:
    # 2000-01-01 noon UTC has JDN 2451545
    fwd = handle_tool("date_to_jdn", {"date": "2000-01-01"})
    assert fwd["ok"] is True
    assert fwd["result"]["jdn"] == 2451545
    assert fwd["result"]["is_leap_year"] is True

    rev = handle_tool("date_to_jdn", {"jdn": 2451545})
    assert rev["ok"] is True
    assert rev["result"]["date"] == "2000-01-01"


def test_solar_times_equinox_and_solstice() -> None:
    eq = handle_tool("solar_times", {"date": "2026-03-20", "lat": 0.0, "lon": 0.0})
    assert eq["ok"] is True
    assert eq["result"]["daylight_hours"] == pytest.approx(12.1, abs=0.25)
    assert eq["result"]["polar_state"] == "normal"

    summer = handle_tool("solar_times", {"date": "2026-06-21", "lat": 75.0, "lon": 0.0})
    assert summer["ok"] is True
    assert summer["result"]["polar_state"] == "polar_day"
    assert summer["result"]["daylight_hours"] == pytest.approx(24.0)


def test_lunar_phase_ref_new_moon() -> None:
    res = handle_tool("lunar_phase", {"date": "2000-01-06"})
    assert res["ok"] is True
    assert res["result"]["phase_en"] == "New Moon"
    assert res["result"]["illumination"] < 0.02


def test_date_diff_business_with_holidays() -> None:
    # 2026-01-05 is Monday, 2026-01-12 is next Monday (7 calendar days, 2 weekend, 5 business)
    res = handle_tool("date_diff_business", {"start": "2026-01-05", "end": "2026-01-12", "holidays": ["2026-01-07"]})
    assert res["ok"] is True
    data = res["result"]
    assert data["calendar_days"] == 7
    assert data["weekend_days"] == 2
    assert data["holiday_weekdays_excluded"] == 1
    assert data["business_days"] == 4


def test_expand_recurrence_weekly_byweekday() -> None:
    res = handle_tool(
        "expand_recurrence",
        {"start": "2026-01-05", "freq": "WEEKLY", "interval": 1, "byweekday": ["MO", "WE", "FR"], "count": 5},
    )
    assert res["ok"] is True
    assert res["result"]["dates"] == [
        "2026-01-05",
        "2026-01-07",
        "2026-01-09",
        "2026-01-12",
        "2026-01-14",
    ]


def test_expand_recurrence_monthly_clamp_and_until() -> None:
    res = handle_tool(
        "expand_recurrence",
        {"start": "2026-01-31", "freq": "MONTHLY", "count": 4, "until": "2026-03-31"},
    )
    assert res["ok"] is True
    assert res["result"]["dates"] == ["2026-01-31", "2026-02-28", "2026-03-31"]


def test_error_handling_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("solar_times", {"date": "2026-01-01", "lat": 95, "lon": 0})["ok"] is False
    assert handle_tool("expand_recurrence", {"start": "2026-01-01", "freq": "HOURLY"})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = main(["--tool", "date_to_jdn", "--args", '{"date":"2026-01-01"}'])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["iso_week"] == 1
    assert main(["--tool", "date_to_jdn", "--args", "{bad"]) == 1
