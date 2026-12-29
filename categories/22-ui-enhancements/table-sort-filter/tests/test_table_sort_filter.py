"""Unit tests for superai-table-sort-filter."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_pagination_window,
    compute_table_facets,
    handle_tool_call,
    query_table_rows,
    summarize_table_columns,
)
from src.table_sort_filter import main


def _sample_rows() -> list[dict]:
    return [
        {"name": "Ada", "dept": "Eng", "score": 98, "active": True},
        {"name": "Grace", "dept": "Eng", "score": 95, "active": True},
        {"name": "Bob", "dept": "Ops", "score": 82, "active": False},
        {"name": "Lin", "dept": "Ops", "score": None, "active": True},
    ]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-table-sort-filter"
    assert [t["name"] for t in TOOL_SPEC] == [
        "query_table_rows",
        "compute_table_facets",
        "summarize_table_columns",
        "build_pagination_window",
    ]


def test_query_table_rows_filter_search_sort_nulls_last() -> None:
    res = query_table_rows(
        _sample_rows(),
        sort=[{"column": "score", "dir": "desc"}],
    )
    assert [r["name"] for r in res["rows"]] == ["Ada", "Grace", "Bob", "Lin"]

    flt = query_table_rows(
        _sample_rows(),
        filters=[{"column": "dept", "op": "eq", "value": "Eng"}, {"column": "score", "op": "gte", "value": 96}],
    )
    assert [r["name"] for r in flt["rows"]] == ["Ada"]

    srch = query_table_rows(_sample_rows(), search="gra")
    assert [r["name"] for r in srch["rows"]] == ["Grace"]


def test_query_table_rows_pagination() -> None:
    res = query_table_rows(_sample_rows(), page=2, page_size=2)
    assert len(res["rows"]) == 2
    assert res["pagination"]["range_label"] == "3-4 of 4"


def test_compute_table_facets() -> None:
    res = compute_table_facets(_sample_rows(), ["dept", "score"])
    assert res["facets"]["dept"]["values"] == [{"value": "Eng", "count": 2}, {"value": "Ops", "count": 2}]
    assert res["facets"]["score"]["null_count"] == 1


def test_summarize_table_columns() -> None:
    res = summarize_table_columns(_sample_rows())
    by_col = {c["column"]: c for c in res["columns"]}
    assert by_col["score"]["type"] == "number"
    assert by_col["score"]["min"] == 82.0
    assert by_col["score"]["max"] == 98.0
    assert by_col["active"]["true_count"] == 3


def test_build_pagination_window_ellipsis() -> None:
    win = build_pagination_window(total_items=200, page=5, page_size=20, sibling_count=1)
    assert win["total_pages"] == 10
    assert "..." in win["pages"]
    assert win["range_label"] == "81-100 of 200"
    empty = build_pagination_window(total_items=0)
    assert empty["range_label"] == "0 of 0"


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="Unsupported filter"):
        query_table_rows(_sample_rows(), filters=[{"column": "score", "op": "magic", "value": 1}])
    with pytest.raises(ValueError, match="non-empty"):
        summarize_table_columns([])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("build_pagination_window", {"total_items": 50, "page": 1, "page_size": 10})
    assert res["total_pages"] == 5
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
