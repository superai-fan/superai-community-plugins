"""Unit tests for superai-chart-a11y-advisor."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_chart_a11y,
    build_fallback_table_html,
    check_palette_contrast,
    generate_chart_alt_text,
    handle_tool_call,
)
from src.chart_a11y_advisor import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-chart-a11y-advisor"
    assert [t["name"] for t in TOOL_SPEC] == [
        "audit_chart_a11y",
        "generate_chart_alt_text",
        "build_fallback_table_html",
        "check_palette_contrast",
    ]


def test_check_palette_contrast() -> None:
    res = check_palette_contrast(["#005a9c", "#fef08a"], background="#ffffff", min_ratio=3.0)
    assert res["all_pass"] is False
    assert res["failing_count"] == 1
    assert res["results"][0]["passes_target"] is True
    assert res["results"][1]["suggested_replacement"] is not None
    with pytest.raises(ValueError, match="Invalid hex"):
        check_palette_contrast(["notacolor"])


def test_generate_chart_alt_text_bilingual() -> None:
    res = generate_chart_alt_text(
        labels=["Q1", "Q2", "Q3"],
        series=[{"name": "Revenue", "values": [10, 15, 25]}],
        chart_type="bar",
        title="Quarterly Revenue",
        unit="M",
    )
    assert res["series_stats"][0]["trend"] == "upward"
    assert res["series_stats"][0]["peak_label"] == "Q3"
    assert "Quarterly Revenue" in res["alt_text_en"]["long"]
    assert "上升" in res["alt_text_zh"]["long"]


def test_audit_chart_a11y_compliant() -> None:
    res = audit_chart_a11y(
        labels=["Jan", "Feb", "Mar"],
        series=[
            {"name": "A", "color": "#005a9c", "marker": "circle", "values": [1, 2, 3]},
            {"name": "B", "color": "#b45309", "marker": "square", "values": [2, 3, 4]},
        ],
        title="Monthly Trend",
        has_data_table=True,
        has_alt_text=True,
    )
    assert res["compliant"] is True
    assert res["score"] == 100


def test_audit_chart_a11y_flags_color_only_and_pie() -> None:
    res = audit_chart_a11y(
        labels=[f"C{i}" for i in range(8)],
        series=[
            {"name": "A", "color": "#fef08a", "values": [1] * 8},
            {"name": "B", "color": "#e5e7eb", "values": [2] * 8},
        ],
        chart_type="pie",
        title="",
        has_data_table=False,
        has_alt_text=False,
        has_legend=False,
    )
    rules = {f["rule"] for f in res["findings"]}
    assert res["compliant"] is False
    assert {
        "missing-title",
        "missing-alt-text",
        "missing-fallback-table",
        "color-only-encoding",
        "low-series-contrast",
        "too-many-pie-slices",
    } <= rules


def test_audit_dense_axis_labels() -> None:
    res = audit_chart_a11y(
        labels=[f"D{i}" for i in range(25)],
        series=[{"name": "Hits", "color": "#005a9c", "values": list(range(25))}],
        chart_type="line",
        title="Daily Hits",
        width_px=500,
        has_data_table=True,
        has_alt_text=True,
    )
    assert any(f["rule"] == "dense-axis-labels" for f in res["findings"])


def test_build_fallback_table_html_zero_cdn_and_escaped() -> None:
    res = build_fallback_table_html(
        labels=["<b>Q1</b>", "Q2"],
        series=[{"name": "Sales", "values": [100, 150]}],
        title="Sales <2026>",
        unit="USD",
    )
    markup = res["html"]
    assert "<caption>Sales &lt;2026&gt;</caption>" in markup
    assert 'scope="col"' in markup
    assert 'scope="row"' in markup
    assert "&lt;b&gt;Q1&lt;/b&gt;" in markup
    assert "https://" not in markup
    assert "http://" not in markup


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("check_palette_contrast", {"colors": ["#000000"], "background": "#ffffff"})
    assert res["results"][0]["contrast_ratio"] == 21.0
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
