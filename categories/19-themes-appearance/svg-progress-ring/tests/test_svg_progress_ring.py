"""Unit tests for svg-progress-ring."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_arc_geometry,
    handle_tool_call,
    main,
    render_activity_rings,
    render_radial_ring,
    render_semi_gauge,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-svg-progress-ring"
    assert {t["name"] for t in TOOL_SPEC} == {
        "render_radial_ring",
        "render_semi_gauge",
        "render_activity_rings",
        "compute_arc_geometry",
    }


def test_compute_arc_geometry_full_and_semi() -> None:
    full = compute_arc_geometry(radius=50.0, fraction=0.5, sweep_degrees=360.0)
    assert abs(full["visible_length"] - full["dashoffset"]) < 0.05
    semi = compute_arc_geometry(radius=50.0, fraction=1.0, sweep_degrees=180.0)
    assert semi["dashoffset"] == 0.0
    assert abs(semi["arc_length"] - full["full_circumference"] / 2.0) < 0.05


def test_render_radial_ring_aria_and_xml() -> None:
    res = render_radial_ring(value=75, label="Build <OK>", theme="dark", color="#38bdf8")
    assert res["percent"] == 75.0
    assert 'role="progressbar"' in res["svg"]
    assert 'aria-valuenow="75"' in res["svg"]
    assert "Build &lt;OK&gt;" in res["svg"]
    assert "<script" not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_render_semi_gauge_zones() -> None:
    high = render_semi_gauge(value=90, label="Health")
    mid = render_semi_gauge(value=55, label="Health")
    low = render_semi_gauge(value=20, label="Health")
    assert high["zone_color"] == "#10b981"
    assert mid["zone_color"] == "#f59e0b"
    assert low["zone_color"] == "#ef4444"
    assert 'role="meter"' in high["svg"]
    ET.fromstring(high["svg"])


def test_render_activity_rings_valid_xml() -> None:
    out = render_activity_rings(
        [
            {"label": "Move", "percent": 82},
            {"label": "Focus", "percent": 65},
            {"label": "Sleep", "percent": 90},
        ],
        theme="dark",
    )
    assert out["ring_count"] == 3
    root = ET.fromstring(out["svg"])
    assert root.tag.endswith("svg")


def test_render_radial_ring_clamps_out_of_range() -> None:
    over = render_radial_ring(value=140, min_val=0, max_val=100)
    assert over["fraction"] == 1.0
    under = render_radial_ring(value=-10, min_val=0, max_val=100)
    assert under["fraction"] == 0.0


def test_handle_tool_call_and_cli_roundtrip(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("compute_arc_geometry", {"radius": 40, "fraction": 0.25})
    assert res["radius"] == 40.0
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "render_semi_gauge", "--args", '{"value": 80}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["zone_color"] == "#10b981"


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        compute_arc_geometry(radius=0, fraction=0.5)
    with pytest.raises(ValueError):
        compute_arc_geometry(radius=20, fraction=1.5)
    with pytest.raises(ValueError):
        render_radial_ring(min_val=100, max_val=50)
    with pytest.raises(ValueError):
        render_radial_ring(color="not-hex")
    with pytest.raises(ValueError):
        render_activity_rings(rings=[{"label": "OnlyOne", "percent": 50}])
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})
