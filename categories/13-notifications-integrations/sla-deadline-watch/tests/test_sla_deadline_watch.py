"""Tests for sla-deadline-watch plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import sla_deadline_watch as mod  # noqa: E402


def test_manifest_schema() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID == "superai-sla-deadline-watch"
    assert manifest["category"] == "通知与集成"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert len(manifest) == 14


def test_calculate_deadline_skips_weekend_and_holiday() -> None:
    # Friday 2026-12-25 16:00 + 6 business hours (09:00-18:00), Mon 2026-12-28 holiday
    resp = mod.handle_tool(
        "calculate_deadline",
        {
            "start_time": "2026-12-25T16:00:00Z",
            "sla_minutes": 360,
            "work_start": "09:00",
            "work_end": "18:00",
            "holidays": ["2026-12-28"],
        },
    )
    assert resp["ok"] is True
    # 2h Fri (16->18), skip Sat/Sun, skip Mon holiday, +4h Tue (09->13)
    assert resp["result"]["due_time_utc"] == "2026-12-29T13:00:00+00:00"


def test_calculate_deadline_countdown_and_breach() -> None:
    resp = mod.handle_tool(
        "calculate_deadline",
        {
            "start_time": "2026-12-28T09:00:00Z",
            "now_time": "2026-12-28T13:30:00Z",
            "sla_minutes": 240,
            "work_start": "09:00",
            "work_end": "18:00",
        },
    )
    assert resp["ok"] is True
    res = resp["result"]
    assert res["breached"] is True
    assert res["overdue_business_minutes"] == 30
    assert res["remaining_business_minutes"] == 0


def test_classify_burn_rate_tiers() -> None:
    assert mod.handle_tool("classify_burn_rate", {"total_minutes": 100, "elapsed_minutes": 20})["result"]["risk_tier"] == "healthy"
    assert mod.handle_tool("classify_burn_rate", {"total_minutes": 100, "elapsed_minutes": 55})["result"]["risk_tier"] == "watch"
    assert mod.handle_tool("classify_burn_rate", {"total_minutes": 100, "elapsed_minutes": 80})["result"]["risk_tier"] == "warning"
    assert mod.handle_tool("classify_burn_rate", {"total_minutes": 100, "elapsed_minutes": 92})["result"]["risk_tier"] == "critical"
    assert mod.handle_tool("classify_burn_rate", {"total_minutes": 100, "elapsed_minutes": 105})["result"]["risk_tier"] == "breached"


def test_build_escalation_schedule() -> None:
    resp = mod.handle_tool(
        "build_escalation_schedule",
        {
            "start_time": "2026-12-28T09:00:00Z",
            "sla_minutes": 480,
            "work_start": "09:00",
            "work_end": "17:00",
        },
    )
    assert resp["ok"] is True
    res = resp["result"]
    assert res["milestone_count"] == 4
    assert res["schedule"][0]["percent"] == 50.0
    assert res["schedule"][0]["trigger_time"].startswith("2026-12-28T13:00:00")
    assert res["schedule"][-1]["level"] == "critical"


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("calculate_deadline", {"start_time": "2026-12-28T09:00:00Z", "sla_minutes": 0})["ok"] is False
    assert mod.handle_tool("classify_burn_rate", {"total_minutes": 0, "elapsed_minutes": 10})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 3

    rc = mod.main([
        "--tool",
        "classify_burn_rate",
        "--args",
        json.dumps({"total_minutes": 120, "elapsed_minutes": 96}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["risk_tier"] == "warning"
