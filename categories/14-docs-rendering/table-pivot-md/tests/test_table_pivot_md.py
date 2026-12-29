"""Unit tests for table-pivot-md plugin."""

from __future__ import annotations

import json

import pytest

from src.table_pivot_md import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_group_rollup,
    compute_pivot_matrix,
    handle_tool_call,
    main,
    render_pivot_html,
    render_pivot_markdown,
)

SALES = [
    {"region": "华东", "quarter": "Q1", "amount": 100},
    {"region": "华东", "quarter": "Q1", "amount": 50},
    {"region": "华东", "quarter": "Q2", "amount": 200},
    {"region": "North", "quarter": "Q1", "amount": 150},
    {"region": "North", "quarter": "Q2", "amount": 300},
]


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-table-pivot-md"
    assert {t["name"] for t in TOOL_SPEC} == {
        "compute_pivot_matrix",
        "render_pivot_markdown",
        "render_pivot_html",
        "compute_group_rollup",
    }


def test_compute_pivot_sum_and_totals() -> None:
    res = compute_pivot_matrix(SALES, "region", "quarter", "amount", agg="sum")
    assert res["row_keys"] == ["华东", "North"]
    assert res["col_keys"] == ["Q1", "Q2"]
    assert res["matrix"]["华东"]["Q1"] == 150.0
    assert res["row_totals"]["North"] == 450.0
    assert res["col_totals"]["Q2"] == 500.0
    assert res["grand_total"] == 800.0


def test_compute_pivot_count_avg_min_max() -> None:
    cnt = compute_pivot_matrix(SALES, "region", "quarter", agg="count")
    assert cnt["matrix"]["华东"]["Q1"] == 2
    avg = compute_pivot_matrix(SALES, "region", "quarter", "amount", agg="avg")
    assert avg["matrix"]["华东"]["Q1"] == 75.0
    mn = compute_pivot_matrix(SALES, "region", "quarter", "amount", agg="min")
    assert mn["matrix"]["华东"]["Q1"] == 50.0
    mx = compute_pivot_matrix(SALES, "region", "quarter", "amount", agg="max")
    assert mx["matrix"]["华东"]["Q1"] == 100.0


def test_render_pivot_markdown_with_percent() -> None:
    out = render_pivot_markdown(
        SALES, "region", "quarter", "amount", agg="sum", decimals=0, show_percent=True
    )
    assert out["row_count"] == 2
    assert "华东" in out["markdown"]
    assert "18.8%" in out["markdown"]
    assert "800" in out["markdown"]


def test_render_pivot_html_escaped_zero_cdn() -> None:
    out = render_pivot_html(
        SALES, "region", "quarter", "amount", title="Q1 & Q2 <Sales>", decimals=0
    )
    assert "Q1 &amp; Q2 &lt;Sales&gt;" in out["html"]
    assert "<script" not in out["html"].lower()
    assert "https://" not in out["html"]


def test_compute_group_rollup_sorted() -> None:
    out = compute_group_rollup(SALES, ["region"], value_field="amount", agg="sum")
    assert out["group_count"] == 2
    assert out["groups"][0]["region"] == "North"
    assert out["groups"][0]["value"] == 450.0


def test_empty_rows_and_validation() -> None:
    empty = render_pivot_markdown([], "region", "quarter", "amount")
    assert empty["markdown"] == "_No data_"
    with pytest.raises(ValueError, match="Unsupported agg"):
        compute_pivot_matrix(SALES, "region", "quarter", "amount", agg="median")
    with pytest.raises(ValueError, match="value_field is required"):
        compute_pivot_matrix(SALES, "region", "quarter", agg="sum")


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call(
        "compute_pivot_matrix",
        {"rows": SALES, "row_field": "region", "col_field": "quarter", "value_field": "amount"},
    )
    assert res["grand_total"] == 800.0
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("invalid", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
