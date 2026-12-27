"""Unit tests for superai-chart-color-audit."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_chart_palette,
    audit_legend_clarity,
    handle_tool_call,
    render_palette_preview_svg,
    suggest_marker_fallbacks,
)
from src.chart_color_audit import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-chart-color-audit"
    assert [t["name"] for t in TOOL_SPEC] == [
        "audit_chart_palette",
        "suggest_marker_fallbacks",
        "audit_legend_clarity",
        "render_palette_preview_svg",
    ]


def test_audit_categorical_safe_vs_cvd_collision() -> None:
    safe = audit_chart_palette(["#0072b2", "#d55e00", "#334155"], palette_type="categorical")
    assert safe["accessible"] is True
    assert safe["cvd_collisions"] == []

    # Red/green pair collapses under deuteranopia/protanopia
    rg = audit_chart_palette(["#c92a2a", "#2b8a3e"], palette_type="categorical")
    assert rg["accessible"] is False
    assert rg["cvd_collisions"]


def test_audit_sequential_monotonicity() -> None:
    ok = audit_chart_palette(["#e0f2fe", "#38bdf8", "#0369a1"], palette_type="sequential")
    assert ok["monotonic_luminance"] is True

    bad = audit_chart_palette(["#e0f2fe", "#0369a1", "#bae6fd"], palette_type="sequential")
    assert bad["monotonic_luminance"] is False
    assert any(i["rule"] == "non-monotonic-luminance" for i in bad["issues"])


def test_audit_diverging_midpoint() -> None:
    bad = audit_chart_palette(["#1d4ed8", "#1e293b", "#dc2626"], palette_type="diverging")
    assert any(i["rule"] == "diverging-midpoint-dark" for i in bad["issues"])


def test_suggest_marker_fallbacks() -> None:
    res = suggest_marker_fallbacks(["Web", "iOS", "Android"])
    assert res["series_count"] == 3
    assert len({a["marker"] for a in res["assignments"]}) == 3
    assert len({a["dash_array"] for a in res["assignments"]}) == 3


def test_audit_legend_clarity() -> None:
    good = audit_legend_clarity([{"label": "Web", "color": "#0072b2"}, {"label": "API", "color": "#d55e00"}])
    assert good["clear"] is True

    bad = audit_legend_clarity([
        {"label": "Dup", "color": "#fefefe"},
        {"label": "Dup", "color": "#0072b2"},
        {"label": "A" * 35, "color": "#d55e00"},
    ])
    rules = {i["rule"] for i in bad["issues"]}
    assert bad["clear"] is False
    assert {"duplicate-label", "weak-swatch", "label-too-long"} <= rules


def test_render_palette_preview_svg_zero_cdn() -> None:
    res = render_palette_preview_svg(["#0072b2", "#d55e00"], title="Safe <Set>")
    assert "<svg " in res["svg"]
    assert "Safe &lt;Set&gt;" in res["svg"]
    assert "https://" not in res["svg"]
    assert "http://" not in res["svg"]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("suggest_marker_fallbacks", {"series_names": ["A", "B"]})
    assert res["series_count"] == 2
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
