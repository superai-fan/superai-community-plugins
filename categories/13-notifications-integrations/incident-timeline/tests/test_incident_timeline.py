"""Unit tests for incident-timeline."""

from __future__ import annotations

import json

import pytest

from src.incident_timeline import (
    PLUGIN_ID,
    TOOL_SPEC,
    correlate_timeline_logs,
    extract_milestone_gaps,
    handle_tool_call,
    main,
    render_timeline_markdown,
    render_timeline_svg,
)


def _sample_logs() -> list[dict[str, str]]:
    return [
        {"source": "chat", "timestamp": "2026-06-29T10:25:00Z", "actor": "alice", "message": "Rollback completed"},
        {"source": "deploy", "timestamp": "2026-06-29T10:00:00Z", "actor": "ci", "message": "Deployed v3.1"},
        {"source": "alert", "timestamp": "2026-06-29T10:05:00Z", "actor": "bot", "message": "5xx spike alert"},
        {"source": "alert", "timestamp": "2026-06-29T10:05:00Z", "actor": "bot", "message": "5xx spike alert"},
        {"source": "status", "timestamp": "2026-06-29T10:40:00Z", "actor": "ic", "message": "Service fully resolved"},
    ]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-incident-timeline"
    assert [t["name"] for t in TOOL_SPEC] == [
        "correlate_timeline_logs",
        "extract_milestone_gaps",
        "render_timeline_markdown",
        "render_timeline_svg",
    ]


def test_correlate_timeline_logs_dedups_and_finds_gaps() -> None:
    tl = correlate_timeline_logs(_sample_logs(), silence_threshold_minutes=15)
    assert tl["event_count"] == 4
    assert tl["duplicates_removed"] == 1
    assert tl["span_minutes"] == 40.0
    assert len(tl["silence_gaps"]) == 1
    assert tl["silence_gaps"][0]["gap_minutes"] == 20.0


def test_extract_milestone_gaps() -> None:
    ms = extract_milestone_gaps(_sample_logs())
    d = ms["durations_minutes"]
    assert d["deploy_to_alert"] == 5.0
    assert d["alert_to_mitigation"] == 20.0
    assert d["mitigation_to_resolved"] == 15.0
    assert d["alert_to_resolved"] == 35.0


def test_render_timeline_markdown() -> None:
    out = render_timeline_markdown(_sample_logs(), incident_id="INC-88")
    assert "# Incident Timeline: INC-88" in out["markdown"]
    assert "| 1 | 2026-06-29T10:00:00Z | deploy |" in out["markdown"]


def test_render_timeline_svg_zero_cdn() -> None:
    out = render_timeline_svg(_sample_logs(), incident_id="INC-88", width=800)
    assert out["zero_cdn"] is True
    assert out["svg"].startswith("<svg ")
    assert "INC-88 Timeline" in out["svg"]
    assert "cdn." not in out["svg"]


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="positive"):
        correlate_timeline_logs([], silence_threshold_minutes=0)
    with pytest.raises(ValueError, match="width"):
        render_timeline_svg([], width=200)


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("extract_milestone_gaps", {"logs": _sample_logs()})
    assert out["ok"] is True
    assert out["result"]["durations_minutes"]["alert_to_resolved"] == 35.0

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4


def test_empty_logs_handled() -> None:
    tl = correlate_timeline_logs([])
    assert tl["event_count"] == 0
    assert tl["span_minutes"] == 0.0
