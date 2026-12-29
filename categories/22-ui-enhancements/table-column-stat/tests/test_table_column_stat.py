import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    profile_table_columns,
    render_column_summary_html,
    render_databar_svg,
    render_profiled_table_html,
)
from src.table_column_stat import main

SAMPLE_ROWS = [
    {"service": "auth", "latency": 40, "errors": 0},
    {"service": "api", "latency": 100, "errors": 2},
    {"service": "search", "latency": 160, "errors": None},
    {"service": "auth", "latency": 80, "errors": 1},
]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-table-column-stat"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "profile_table_columns",
        "render_databar_svg",
        "render_profiled_table_html",
        "render_column_summary_html",
    }


def test_profile_table_columns():
    res = profile_table_columns(SAMPLE_ROWS)
    assert res["row_count"] == 4
    by_name = {c["name"]: c for c in res["columns"]}
    assert by_name["service"]["type"] == "categorical"
    assert by_name["service"]["distinct_count"] == 3
    assert by_name["latency"]["type"] == "numeric"
    assert by_name["latency"]["min"] == 40.0
    assert by_name["latency"]["median"] == 90.0
    assert by_name["latency"]["max"] == 160.0
    assert by_name["errors"]["null_pct"] == 25.0


def test_profile_table_columns_empty():
    res = profile_table_columns([])
    assert res["row_count"] == 0
    assert res["columns"] == []


def test_render_databar_svg():
    bar = render_databar_svg(50, 0, 100, width=80, height=10)
    assert bar["ratio"] == 0.5
    assert bar["svg"].startswith("<svg ")
    assert 'width="40.0"' in bar["svg"]
    assert "https://" not in bar["svg"]


def test_render_profiled_table_html():
    res = render_profiled_table_html(SAMPLE_ROWS, title="Latency Report", theme="dark")
    out = res["html"]
    assert "<caption" in out
    assert "<tfoot>" in out
    assert "min 40 | med 90 | max 160" in out
    assert "<svg " in out
    assert "https://" not in out
    assert "<script" not in out.lower()


def test_render_column_summary_html_escapes_and_highlights_null():
    rows = [{"<col>": "x", "val": None}, {"<col>": "y", "val": 10}]
    res = render_column_summary_html(rows, title="<b>Summary</b>")
    out = res["html"]
    assert "&lt;col&gt;" in out
    assert "&lt;b&gt;Summary&lt;/b&gt;" in out
    assert "#dc2626" in out  # 50% null highlights red


def test_handle_tool_call_and_errors():
    out = handle_tool_call("render_databar_svg", {"value": 25, "min_val": 0, "max_val": 100})
    assert out["ratio"] == 0.25

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bogus", {})

    with pytest.raises(ValueError, match="non-empty list"):
        render_profiled_table_html([])

    with pytest.raises(ValueError, match="must be numeric"):
        render_databar_svg("bad", 0, 10)  # type: ignore[arg-type]


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID

    assert main([
        "--tool",
        "profile_table_columns",
        "--args",
        json.dumps({"rows": SAMPLE_ROWS}),
    ]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["column_count"] == 3
