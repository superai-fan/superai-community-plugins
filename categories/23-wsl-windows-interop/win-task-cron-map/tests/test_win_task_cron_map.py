"""Unit tests for win-task-cron-map."""

from __future__ import annotations

import json
import pytest

from src.win_task_cron_map import (
    PLUGIN_ID,
    TOOL_SPEC,
    cron_to_task_spec,
    handle_tool_call,
    main,
    preview_next_runs,
    task_spec_to_cron,
    validate_cron_expr,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-win-task-cron-map"
    assert {t["name"] for t in TOOL_SPEC} == {
        "cron_to_task_spec",
        "task_spec_to_cron",
        "preview_next_runs",
        "validate_cron_expr",
    }


def test_validate_cron_expr_valid_and_invalid() -> None:
    ok = validate_cron_expr("*/15 9-17 * * MON-FRI")
    assert ok["valid"] is True
    assert ok["expanded"]["minute"] == [0, 15, 30, 45]
    assert ok["expanded"]["dow"] == [1, 2, 3, 4, 5]

    assert validate_cron_expr("0 0 * *")["valid"] is False
    assert validate_cron_expr("75 0 * * *")["valid"] is False


def test_cron_to_task_spec_all_triggers() -> None:
    interval = cron_to_task_spec("*/10 * * * *", name="poll")
    assert interval["schedule"]["trigger"] == "interval"
    assert interval["schedule"]["interval_minutes"] == 10

    daily = cron_to_task_spec("30 8 * * *")
    assert daily["schedule"]["trigger"] == "daily"
    assert "08:30" in daily["summary"]

    weekly = cron_to_task_spec("0 9 * * 1-5")
    assert weekly["schedule"]["trigger"] == "weekly"
    assert weekly["schedule"]["days_of_week"] == [1, 2, 3, 4, 5]

    monthly = cron_to_task_spec("15 2 1 * *")
    assert monthly["schedule"]["trigger"] == "monthly"
    assert monthly["schedule"]["day_of_month"] == 1


def test_task_spec_to_cron_roundtrip() -> None:
    weekly = task_spec_to_cron({
        "trigger": "weekly",
        "hour": 9,
        "minute": 30,
        "days_of_week": [1, 2, 3, 4, 5],
    })
    assert weekly["cron"] == "30 9 * * 1-5"

    interval = task_spec_to_cron({"trigger": "interval", "interval_minutes": 15})
    assert interval["cron"] == "*/15 * * * *"

    daily = task_spec_to_cron({"trigger": "daily", "hour": 7, "minute": 0})
    assert daily["cron"] == "0 7 * * *"

    monthly = task_spec_to_cron({"trigger": "monthly", "day_of_month": 15, "hour": 3, "minute": 0})
    assert monthly["cron"] == "0 3 15 * *"


def test_preview_next_runs_daily() -> None:
    res = preview_next_runs("0 8 * * *", start_iso="2026-12-26T00:00:00", count=3)
    assert res["next_runs"] == [
        "2026-12-26T08:00:00",
        "2026-12-27T08:00:00",
        "2026-12-28T08:00:00",
    ]


def test_preview_next_runs_weekdays() -> None:
    # 2026-12-26 is Saturday; next Mon is 2026-12-28
    res = preview_next_runs("30 9 * * 1-5", start_iso="2026-12-26T00:00:00", count=2)
    assert res["next_runs"] == [
        "2026-12-28T09:30:00",
        "2026-12-29T09:30:00",
    ]


def test_task_spec_to_cron_invalid() -> None:
    with pytest.raises(ValueError):
        task_spec_to_cron({"trigger": "yearly"})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("validate_cron_expr", {"cron": "0 12 * * *"})
    assert res["valid"] is True
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
