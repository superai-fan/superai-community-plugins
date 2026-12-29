import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_series_stats,
    evaluate_status_badge,
    handle_tool_call,
    render_spark_table_html,
    render_sparkline_svg,
)
from src.table_spark_html import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-table-spark-html"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "render_sparkline_svg",
        "compute_series_stats",
        "evaluate_status_badge",
        "render_spark_table_html",
    }


def test_render_sparkline_svg_variants():
    line_res = render_sparkline_svg([10, 14, 12, 20], variant="line", label="Signups")
    assert "<polyline" in line_res["svg"]
    assert "<circle" in line_res["svg"]
    assert "Signups" in line_res["svg"]
    assert line_res["stats"]["direction"] == "up"

    area_res = render_sparkline_svg([20, 15, 10], variant="area", label="Errors")
    assert "<polygon" in area_res["svg"]
    assert area_res["stats"]["direction"] == "down"

    bar_res = render_sparkline_svg([5, 5, 5], variant="bar", label="Steady")
    assert bar_res["svg"].count("<rect ") == 3
    assert bar_res["stats"]["direction"] == "flat"


def test_compute_series_stats():
    res = compute_series_stats([
        {"label": "Throughput", "unit": "/s", "values": [100, 120, 150]},
        {"label": "ZeroStart", "values": [0, 5]},
    ])
    assert res["row_count"] == 2
    first = res["rows"][0]
    assert first["latest"] == 150.0
    assert first["delta"] == 50.0
    assert first["pct_change"] == 50.0
    assert first["direction"] == "up"
    assert res["rows"][1]["pct_change"] is None


def test_evaluate_status_badge():
    rules = [
        {"op": "gte", "threshold": 99.5, "label": "SLA OK", "tone": "ok"},
        {"op": "gte", "threshold": 98.0, "label": "Watch", "tone": "warn"},
        {"op": "lt", "threshold": 98.0, "label": "Breach", "tone": "danger"},
    ]
    assert evaluate_status_badge(99.8, rules)["tone"] == "ok"
    assert evaluate_status_badge(98.5, rules)["label"] == "Watch"
    assert evaluate_status_badge(95.0, rules)["tone"] == "danger"
    fallback = evaluate_status_badge(10, [{"op": "eq", "threshold": 99, "label": "Exact", "tone": "info"}])
    assert fallback["tone"] == "neutral"


def test_render_spark_table_html_light_and_dark():
    rows = [
        {
            "label": "Uptime",
            "unit": "%",
            "values": [99.1, 99.4, 99.9],
            "badge_rules": [{"op": "gte", "threshold": 99.5, "label": "Healthy", "tone": "ok"}],
        },
        {
            "label": "Latency",
            "unit": "ms",
            "values": [150, 140, 125],
            "status": "Improved",
            "tone": "info",
        },
    ]
    res = render_spark_table_html(rows, title="Service Health", theme="dark", include_document=True)
    html_out = res["html"]
    assert "<!DOCTYPE html>" in html_out
    assert "<caption" in html_out
    assert 'scope="col"' in html_out
    assert 'scope="row"' in html_out
    assert "<svg " in html_out
    assert "Healthy" in html_out
    assert "Improved" in html_out
    assert "https://" not in html_out
    assert "<script" not in html_out.lower()
    assert res["badge_counts"] == {"ok": 1, "info": 1}


def test_render_spark_table_html_escapes_xss():
    res = render_spark_table_html(
        [{"label": "<img src=x>", "values": [1, 2]}],
        title="<b>Title</b>",
    )
    assert "<img src=x>" not in res["html"]
    assert "&lt;img src=x&gt;" in res["html"]
    assert "&lt;b&gt;Title&lt;/b&gt;" in res["html"]


def test_handle_tool_call_and_errors():
    out = handle_tool_call("render_sparkline_svg", {"values": [1, 2, 3]})
    assert out["stats"]["max"] == 3.0

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown", {})

    with pytest.raises(ValueError, match="non-empty list"):
        render_sparkline_svg([])

    with pytest.raises(ValueError, match="variant"):
        render_sparkline_svg([1, 2], variant="pie")


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID

    assert main([
        "--tool",
        "compute_series_stats",
        "--args",
        json.dumps({"rows": [{"label": "Hits", "values": [1, 4, 2]}]}),
    ]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["rows"][0]["max"] == 4.0
