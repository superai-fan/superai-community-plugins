"""Tests for cron-time-toolkit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import cron_time_toolkit as mod


def test_manifest_valid() -> None:
    manifest_path = Path(__file__).resolve().parents[1] / "superai-plugin.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert len(data) == 14
    assert data["id"] == mod.PLUGIN_ID == "superai-cron-time-toolkit"
    assert data["category"] == "工具与能力"
    assert data["execution_mode"] == "cloud_mcp"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True


def test_parse_cron_aliases_and_bilingual_summary() -> None:
    res = mod.handle_tool("parse_cron", {"expression": "*/15 9-17 * JAN,JUN MON-FRI"})
    assert res["ok"] is True
    data = res["result"]
    assert data["fields"]["minute"] == [0, 15, 30, 45]
    assert data["fields"]["hour"] == list(range(9, 18))
    assert data["fields"]["month"] == [1, 6]
    assert data["fields"]["day_of_week"] == [1, 2, 3, 4, 5]
    assert "Mon" in data["summary_en"]
    assert "周一" in data["summary_zh"]


def test_parse_cron_sunday_seven_normalization() -> None:
    res = mod.handle_tool("parse_cron", {"expression": "0 8 * * 7"})
    assert res["ok"] is True
    assert res["result"]["fields"]["day_of_week"] == [0]


def test_next_runs_weekdays() -> None:
    # 2026-05-01 is Friday
    res = mod.handle_tool(
        "next_runs",
        {
            "expression": "0 9 * * MON-FRI",
            "count": 3,
            "start_time": "2026-05-01T08:30:00Z",
            "tz": "UTC",
        },
    )
    assert res["ok"] is True
    runs = res["result"]["runs"]
    assert runs == [
        "2026-05-01T09:00:00+00:00",
        "2026-05-04T09:00:00+00:00",
        "2026-05-05T09:00:00+00:00",
    ]


def test_convert_timezone_offset_and_named() -> None:
    res = mod.handle_tool(
        "convert_timezone",
        {"timestamp": "2026-05-01T12:00:00Z", "to_tz": "+08:00"},
    )
    assert res["ok"] is True
    assert res["result"]["target_iso"] == "2026-05-01T20:00:00+08:00"
    assert isinstance(res["result"]["unix_epoch"], int)

    res_sh = mod.handle_tool(
        "convert_timezone",
        {"timestamp": "2026-05-01T12:00:00", "from_tz": "UTC", "to_tz": "Asia/Shanghai"},
    )
    assert res_sh["ok"] is True
    assert "20:00:00+08:00" in res_sh["result"]["target_iso"]


def test_error_handling() -> None:
    assert mod.handle_tool("parse_cron", {"expression": "0 9 * *"})["ok"] is False
    assert mod.handle_tool("parse_cron", {"expression": "99 9 * * *"})["ok"] is False
    assert mod.handle_tool("next_runs", {"expression": "0 9 * * *", "count": 100})["ok"] is False
    assert mod.handle_tool("convert_timezone", {"timestamp": "not-a-date", "to_tz": "UTC"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 3

    code = mod.main([
        "--tool", "parse_cron",
        "--args", json.dumps({"expression": "30 2 * * *"}),
    ])
    assert code == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["fields"]["minute"] == [30]
    assert out["result"]["fields"]["hour"] == [2]
