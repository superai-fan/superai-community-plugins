"""Unit tests for svg-funnel-chart plugin."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest

from src.svg_funnel_chart import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_funnel_cohorts,
    compute_funnel_metrics,
    handle_tool_call,
    main,
    render_funnel_markdown,
    render_funnel_svg,
)

FUNNEL = [
    {"label": "Landing", "value": 1000},
    {"label": "Signup", "value": 400},
    {"label": "Activated", "value": 200},
    {"label": "Paid", "value": 50},
]

VARIANT = [
    {"label": "Landing", "value": 1000},
    {"label": "Signup", "value": 450},
    {"label": "Activated", "value": 270},
    {"label": "Paid", "value": 80},
]


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-svg-funnel-chart"
    assert {t["name"] for t in TOOL_SPEC} == {
        "compute_funnel_metrics",
        "render_funnel_svg",
        "compare_funnel_cohorts",
        "render_funnel_markdown",
    }


def test_compute_funnel_metrics() -> None:
    m = compute_funnel_metrics(FUNNEL)
    assert m["overall_conversion_pct"] == 5.0
    assert m["biggest_drop_stage"] == "Paid"
    assert m["biggest_drop_pct"] == 75.0
    assert m["stages"][1]["drop_off_count"] == 600.0


def test_render_funnel_svg_stepped_and_escaped() -> None:
    out = render_funnel_svg(FUNNEL, title="Q4 <Growth>", layout="stepped", theme="dark")
    root = ET.fromstring(out["svg"])
    assert root.tag.endswith("svg")
    assert "Q4 &lt;Growth&gt;" in out["svg"]
    assert "<polygon" in out["svg"]
    assert "<script" not in out["svg"].lower()


def test_render_funnel_svg_horizontal() -> None:
    out = render_funnel_svg(FUNNEL, layout="horizontal", theme="light")
    root = ET.fromstring(out["svg"])
    assert root.tag.endswith("svg")
    assert "<rect" in out["svg"]


def test_compare_funnel_cohorts() -> None:
    res = compare_funnel_cohorts(FUNNEL, VARIANT, baseline_name="A", variant_name="B")
    assert res["winner"] == "B"
    assert res["overall_lift_pp"] == 3.0


def test_render_funnel_markdown() -> None:
    out = render_funnel_markdown(FUNNEL, title="Activation Funnel")
    assert "# Activation Funnel" in out["markdown"]
    assert "| Paid | 50 | 5.0% |" in out["markdown"]


def test_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError, match="non-empty list"):
        compute_funnel_metrics([])
    with pytest.raises(ValueError, match="must be >= 0"):
        compute_funnel_metrics([{"label": "Bad", "value": -1}])
    with pytest.raises(ValueError, match="Unsupported layout"):
        render_funnel_svg(FUNNEL, layout="radial")


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("compute_funnel_metrics", {"stages": FUNNEL})
    assert res["stage_count"] == 4
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
