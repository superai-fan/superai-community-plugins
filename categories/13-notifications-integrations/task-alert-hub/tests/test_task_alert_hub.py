"""Tests for task-alert-hub plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import task_alert_hub as mod  # noqa: E402


def test_manifest_schema() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID == "superai-task-alert-hub"
    assert manifest["category"] == "通知与集成"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert len(manifest) == 14


def test_evaluate_escalation_promotes_severity() -> None:
    resp = mod.handle_tool(
        "evaluate_escalation",
        {"severity": "warning", "retry_count": 3, "duration_seconds": 120},
    )
    assert resp["ok"] is True
    res = resp["result"]
    assert res["escalated"] is True
    assert res["effective_severity"] == "high"
    assert "chat_realtime" in res["channels"]


def test_route_alert_quiet_hours_suppresses_non_critical() -> None:
    resp = mod.handle_tool(
        "route_alert",
        {
            "alert": {
                "title": "Nightly backup finished",
                "task_id": "job-42",
                "severity": "info",
                "timestamp": "2026-12-26T15:30:00Z",  # 23:30 UTC+8
            },
            "quiet_hours": {
                "enabled": True,
                "start": "22:00",
                "end": "07:00",
                "utc_offset_minutes": 480,
                "bypass_severity": "critical",
            },
        },
    )
    assert resp["ok"] is True
    res = resp["result"]
    assert res["deliver"] is False
    assert res["suppressed_by"] == "quiet_hours"
    assert res["in_quiet_hours"] is True
    assert "inbox" in res["deferred_channels"]


def test_route_alert_critical_bypasses_quiet_hours() -> None:
    resp = mod.handle_tool(
        "route_alert",
        {
            "alert": {
                "title": "Worker failed",
                "task_id": "job-99",
                "severity": "warning",
                "retry_count": 5,
                "timestamp": "2026-12-26T16:10:00Z",  # 00:10 UTC+8
            },
            "quiet_hours": {
                "enabled": True,
                "start": "22:00",
                "end": "07:00",
                "utc_offset_minutes": 480,
                "bypass_severity": "critical",
            },
        },
    )
    assert resp["ok"] is True
    res = resp["result"]
    assert res["deliver"] is True
    assert res["effective_severity"] == "critical"
    assert "oncall_page" in res["channels"]


def test_route_alert_dedup_throttle_window() -> None:
    alert = {
        "source": "scheduler",
        "task_id": "sync-7",
        "status": "failed",
        "title": "Sync timeout",
        "severity": "high",
        "timestamp": "2026-12-26T10:04:00Z",
    }
    resp = mod.handle_tool(
        "route_alert",
        {
            "alert": alert,
            "throttle_seconds": 300,
            "recent_history": [{**alert, "timestamp": "2026-12-26T10:01:00Z"}],
        },
    )
    assert resp["ok"] is True
    assert resp["result"]["action"] == "suppress"
    assert resp["result"]["suppressed_by"] == "throttle_window"


def test_format_payload_variants() -> None:
    alert = {
        "title": "Build passed",
        "task_id": "b-101",
        "severity": "info",
        "status": "completed",
        "summary": "All checks green.",
    }
    md = mod.handle_tool("format_payload", {"alert": alert, "format": "markdown"})
    assert md["ok"] is True
    assert "### [INFO] Build passed" in md["result"]["rendered"]

    plain = mod.handle_tool("format_payload", {"alert": alert, "format": "plain"})
    assert plain["ok"] is True
    assert "Task: b-101" in plain["result"]["rendered"]

    as_json = mod.handle_tool("format_payload", {"alert": alert, "format": "json"})
    assert as_json["ok"] is True
    parsed = json.loads(as_json["result"]["rendered"])
    assert parsed["severity"] == "INFO"


def test_error_handling_and_unknown_tool() -> None:
    assert mod.handle_tool("unknown_tool", {})["ok"] is False
    assert mod.handle_tool("evaluate_escalation", {"severity": "urgent"})["ok"] is False
    assert mod.handle_tool("route_alert", {"alert": {}})["ok"] is False


def test_cli_main(capsys) -> None:
    rc_list = mod.main(["--list-tools"])
    assert rc_list == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == "superai-task-alert-hub"
    assert len(listed["tools"]) == 3

    rc_call = mod.main([
        "--tool",
        "evaluate_escalation",
        "--args",
        json.dumps({"severity": "info", "duration_seconds": 2000}),
    ])
    assert rc_call == 0
    output = json.loads(capsys.readouterr().out)
    assert output["ok"] is True
    assert output["result"]["effective_severity"] == "critical"
