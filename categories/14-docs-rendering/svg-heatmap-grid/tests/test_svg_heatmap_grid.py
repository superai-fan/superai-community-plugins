"""Unit tests for svg-heatmap-grid plugin."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest

from src.svg_heatmap_grid import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_activity_stats,
    handle_tool_call,
    main,
    render_calendar_heatmap_svg,
    render_matrix_heatmap_svg,
    summarize_matrix_hotspots,
)

COUNTS = {
    "2026-12-01": 2,
    "2026-12-02": 5,
    "2026-12-03": 4,
    "2026-12-05": 1,
}


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-svg-heatmap-grid"
    assert {t["name"] for t in TOOL_SPEC} == {
        "compute_activity_stats",
        "render_calendar_heatmap_svg",
        "render_matrix_heatmap_svg",
        "summarize_matrix_hotspots",
    }


def test_compute_activity_stats() -> None:
    s = compute_activity_stats(COUNTS)
    assert s["total"] == 12
    assert s["active_days"] == 4
    assert s["busiest_day"] == "2026-12-02"
    assert s["longest_streak"] == 3


def test_render_calendar_heatmap_svg_valid_and_escaped() -> None:
    out = render_calendar_heatmap_svg(COUNTS, title="Commits <2026>", theme="dark")
    root = ET.fromstring(out["svg"])
    assert root.tag.endswith("svg")
    assert "Commits &lt;2026&gt;" in out["svg"]
    assert "<title>2026-12-02: 5</title>" in out["svg"]
    assert "<script" not in out["svg"].lower()


def test_render_matrix_heatmap_svg() -> None:
    out = render_matrix_heatmap_svg(["API", "DB"], ["Mon", "Tue"], [[10, 2], [0, 8]], title="Load")
    assert ET.fromstring(out["svg"]).tag.endswith("svg")
    assert out["max_value"] == 10.0


def test_summarize_matrix_hotspots() -> None:
    res = summarize_matrix_hotspots(["API", "DB"], ["Mon", "Tue"], [[10, 2], [0, 8]], top_k=2)
    assert res["top_hotspots"][0] == {"row": "API", "col": "Mon", "value": 10.0}
    assert res["row_totals"] == {"API": 12.0, "DB": 8.0}
    assert res["col_totals"] == {"Mon": 10.0, "Tue": 10.0}


def test_empty_counts() -> None:
    s = compute_activity_stats({})
    assert s["total"] == 0
    out = render_calendar_heatmap_svg({})
    assert ET.fromstring(out["svg"]).tag.endswith("svg")


def test_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError, match="Unsupported theme"):
        render_calendar_heatmap_svg(COUNTS, theme="neon")
    with pytest.raises(ValueError, match="row count must match"):
        render_matrix_heatmap_svg(["A", "B"], ["X"], [[1]])


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("compute_activity_stats", {"counts": COUNTS})
    assert res["longest_streak"] == 3
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
