"""Unit tests for gantt-timeline-svg plugin."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest

from src.gantt_timeline_svg import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_cpm_schedule,
    handle_tool_call,
    main,
    render_gantt_mermaid,
    render_gantt_svg,
    validate_project_plan,
)

TASKS = [
    {"id": "T1", "name": "Design", "duration_days": 3, "progress": 100},
    {"id": "T2", "name": "Backend", "duration_days": 6, "depends_on": ["T1"], "progress": 50},
    {"id": "T3", "name": "Docs", "duration_days": 2, "depends_on": ["T1"], "progress": 25},
    {"id": "M1", "name": "Launch <GA>", "milestone": True, "depends_on": ["T2", "T3"]},
]


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-gantt-timeline-svg"
    assert {t["name"] for t in TOOL_SPEC} == {
        "validate_project_plan",
        "compute_cpm_schedule",
        "render_gantt_svg",
        "render_gantt_mermaid",
    }


def test_validate_project_plan_valid_and_cycle() -> None:
    assert validate_project_plan(TASKS)["valid"] is True

    cyclic = [
        {"id": "A", "duration_days": 2, "depends_on": ["B"]},
        {"id": "B", "duration_days": 2, "depends_on": ["A"]},
    ]
    bad = validate_project_plan(cyclic)
    assert bad["valid"] is False
    assert bad["has_cycle"] is True


def test_compute_cpm_schedule_critical_path_and_slack() -> None:
    cpm = compute_cpm_schedule(TASKS)
    assert cpm["total_duration_days"] == 9.0
    assert cpm["critical_path"] == ["T1", "T2", "M1"]
    by_id = {t["id"]: t for t in cpm["schedule"]}
    assert by_id["T3"]["slack_days"] == 4.0
    assert by_id["T2"]["slack_days"] == 0.0


def test_render_gantt_svg_valid_xml_light_and_dark() -> None:
    light = render_gantt_svg(TASKS, title="Q4 <Plan>", theme="light")
    root = ET.fromstring(light["svg"])
    assert root.tag.endswith("svg")
    assert "Q4 &lt;Plan&gt;" in light["svg"]
    assert "<polygon" in light["svg"]

    dark = render_gantt_svg(TASKS, theme="dark")
    ET.fromstring(dark["svg"])
    assert "#0f172a" in dark["svg"]


def test_render_gantt_mermaid_output() -> None:
    out = render_gantt_mermaid(TASKS, title="Release", start_date="2026-12-01")
    md = out["mermaid"]
    assert md.startswith("gantt")
    assert "crit, T2, 2026-12-04, 6d" in md
    assert "milestone, M1, 2026-12-10, 0d" in md


def test_invalid_theme_raises() -> None:
    with pytest.raises(ValueError, match="Unsupported theme"):
        render_gantt_svg(TASKS, theme="neon")


def test_dangling_dependency_raises_in_cpm() -> None:
    with pytest.raises(ValueError, match="unknown task"):
        compute_cpm_schedule([{"id": "T1", "depends_on": ["NOPE"]}])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("compute_cpm_schedule", {"tasks": TASKS})
    assert out["total_duration_days"] == 9.0
