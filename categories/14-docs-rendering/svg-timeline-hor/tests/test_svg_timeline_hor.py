"""Unit tests for svg-timeline-hor plugin."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest

from src.svg_timeline_hor import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    main,
    render_roadmap_markdown,
    render_roadmap_svg,
    summarize_roadmap,
    validate_roadmap,
)

ROADMAP = {
    "title": "2027 Platform <Roadmap>",
    "quarters": ["Q1", "Q2", "Q3", "Q4"],
    "milestones": [
        {"label": "Beta Launch", "at": 1.0},
        {"label": "GA Release", "at": 3.0},
    ],
    "lanes": [
        {
            "name": "Core Engine",
            "items": [
                {"title": "Schema v2", "start": 0, "end": 1.5, "status": "done"},
                {"title": "Streaming Sync", "start": 1.5, "end": 3.5, "status": "in_progress"},
            ],
        },
        {
            "name": "Developer UX",
            "items": [
                {"title": "CLI Polish", "start": 1, "end": 2.5, "status": "planned"},
                {"title": "SSO Audit", "start": 2.5, "end": 4, "status": "at_risk"},
            ],
        },
    ],
}


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-svg-timeline-hor"
    assert {t["name"] for t in TOOL_SPEC} == {
        "validate_roadmap",
        "render_roadmap_svg",
        "render_roadmap_markdown",
        "summarize_roadmap",
    }


def test_validate_roadmap_clean() -> None:
    res = validate_roadmap(ROADMAP)
    assert res["valid"] is True
    assert res["error_count"] == 0


def test_validate_roadmap_catches_errors() -> None:
    bad = {
        "quarters": ["Q1", "Q2"],
        "milestones": [{"label": "Too Late", "at": 5}],
        "lanes": [{"name": "A", "items": [{"title": "Bad", "start": 2, "end": 1, "status": "weird"}]}],
    }
    res = validate_roadmap(bad)
    assert res["valid"] is False
    codes = {i["code"] for i in res["issues"]}
    assert codes == {"invalid_span", "invalid_milestone", "unknown_status"}


def test_render_roadmap_svg_valid_and_escaped() -> None:
    out = render_roadmap_svg(ROADMAP, theme="dark")
    assert ET.fromstring(out["svg"]).tag.endswith("svg")
    assert "2027 Platform &lt;Roadmap&gt;" in out["svg"]
    assert "<polygon" in out["svg"]
    assert "<script" not in out["svg"].lower()


def test_render_roadmap_markdown() -> None:
    out = render_roadmap_markdown(ROADMAP)
    assert out["lane_count"] == 2
    assert "## Milestones" in out["markdown"]
    assert "GA Release" in out["markdown"]


def test_summarize_roadmap() -> None:
    s = summarize_roadmap(ROADMAP)
    assert s["item_count"] == 4
    assert s["milestone_count"] == 2
    assert s["by_status"]["done"] == 1
    assert s["by_lane"]["Core Engine"] == 2


def test_invalid_theme_and_missing_quarters() -> None:
    with pytest.raises(ValueError, match="Unsupported theme"):
        render_roadmap_svg(ROADMAP, theme="sepia")
    with pytest.raises(ValueError, match="non-empty list"):
        validate_roadmap({"quarters": [], "lanes": []})


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("summarize_roadmap", {"roadmap": ROADMAP})
    assert res["item_count"] == 4
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
