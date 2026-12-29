"""Unit tests for svg-bar-spark-cmp plugin."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest

from src.svg_bar_spark_cmp import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_bullet_periods,
    handle_tool_call,
    main,
    render_bullet_markdown,
    render_bullet_svg,
    score_bullet_metrics,
)

METRICS_PREV = [
    {"label": "Uptime", "actual": 98.0, "target": 99.5, "unit": "%", "ranges": [95, 99, 100]},
    {"label": "Adoption", "actual": 62, "target": 60, "unit": "%", "ranges": [40, 60, 100]},
]

METRICS_CURR = [
    {"label": "Uptime", "actual": 99.6, "target": 99.5, "unit": "%", "ranges": [95, 99, 100]},
    {"label": "Adoption", "actual": 58, "target": 60, "unit": "%", "ranges": [40, 60, 100]},
]


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-svg-bar-spark-cmp"
    assert {t["name"] for t in TOOL_SPEC} == {
        "score_bullet_metrics",
        "render_bullet_svg",
        "render_bullet_markdown",
        "compare_bullet_periods",
    }


def test_score_bullet_metrics() -> None:
    res = score_bullet_metrics(METRICS_CURR)
    assert res["metric_count"] == 2
    assert res["on_target_count"] == 1
    assert res["metrics"][0]["band"] == "good"
    assert res["metrics"][1]["band"] == "satisfactory"


def test_render_bullet_svg_valid_and_escaped() -> None:
    out = render_bullet_svg(METRICS_CURR, title="Q4 <KPIs>", theme="dark")
    assert ET.fromstring(out["svg"]).tag.endswith("svg")
    assert "Q4 &lt;KPIs&gt;" in out["svg"]
    assert "<script" not in out["svg"].lower()


def test_render_bullet_svg_light_theme() -> None:
    out = render_bullet_svg(METRICS_PREV, theme="light")
    assert ET.fromstring(out["svg"]).tag.endswith("svg")
    assert out["on_target_count"] == 1


def test_render_bullet_markdown() -> None:
    out = render_bullet_markdown(METRICS_CURR, title="Ops KPIs")
    assert "# Ops KPIs" in out["markdown"]
    assert "| Uptime | 99.6% | 99.5% |" in out["markdown"]


def test_compare_bullet_periods() -> None:
    cmp_res = compare_bullet_periods(METRICS_PREV, METRICS_CURR)
    by_lbl = {d["label"]: d for d in cmp_res["deltas"]}
    assert by_lbl["Uptime"]["status"] == "improved"
    assert by_lbl["Uptime"]["band_change"] == "satisfactory -> good"
    assert by_lbl["Adoption"]["status"] == "regressed"


def test_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError, match="non-empty list"):
        score_bullet_metrics([])
    with pytest.raises(ValueError, match="Unsupported theme"):
        render_bullet_svg(METRICS_CURR, theme="neon")


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("score_bullet_metrics", {"metrics": METRICS_CURR})
    assert res["on_target_count"] == 1
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
