"""Unit tests for table-diff-render plugin."""

from __future__ import annotations

import json

import pytest

from src.table_diff_render import (
    PLUGIN_ID,
    TOOL_SPEC,
    diff_tables,
    handle_tool_call,
    main,
    render_table_diff_html,
    render_table_diff_markdown,
    summarize_numeric_deltas,
)

OLD_CSV = """sku,name,price,stock
A1,Widget,10.0,50
B2,Gadget,20.0,30
C3,Legacy,5.0,10
"""

NEW_CSV = """sku,name,price,stock,tier
A1,Widget,12.5,45,pro
B2,Gadget,20.0,30,std
D4,Sensor <v2>,35.0,100,pro
"""


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-table-diff-render"
    assert {t["name"] for t in TOOL_SPEC} == {
        "diff_tables",
        "summarize_numeric_deltas",
        "render_table_diff_markdown",
        "render_table_diff_html",
    }


def test_diff_tables_csv_row_and_col_changes() -> None:
    res = diff_tables(OLD_CSV, NEW_CSV, key_columns=["sku"], source_format="csv")
    assert res["counts"] == {"added": 1, "removed": 1, "modified": 2, "unchanged": 0}
    assert res["added_columns"] == ["tier"]
    a1 = next(r for r in res["rows"] if r["key"] == "A1")
    assert a1["changes"]["price"]["delta"] == 2.5


def test_diff_tables_json_composite_key() -> None:
    old = [{"org": "x", "id": 1, "val": 10}, {"org": "x", "id": 2, "val": 20}]
    new = [{"org": "x", "id": 1, "val": 10}, {"org": "x", "id": 2, "val": 25}]
    res = diff_tables(old, new, key_columns=["org", "id"], source_format="json")
    assert res["counts"]["unchanged"] == 1
    assert res["counts"]["modified"] == 1


def test_summarize_numeric_deltas() -> None:
    s = summarize_numeric_deltas(OLD_CSV, NEW_CSV, key_columns=["sku"])
    assert s["numeric_deltas"]["price"]["net_delta"] == 2.5
    assert s["numeric_deltas"]["stock"]["net_delta"] == -5.0


def test_render_table_diff_markdown() -> None:
    out = render_table_diff_markdown(OLD_CSV, NEW_CSV, key_columns=["sku"], title="Catalog Diff")
    assert "# Catalog Diff" in out["markdown"]
    assert "`A1`" in out["markdown"]
    assert "**ADDED**" in out["markdown"]


def test_render_table_diff_html_zero_cdn_and_escaped() -> None:
    out = render_table_diff_html(OLD_CSV, NEW_CSV, key_columns=["sku"], title="Price <Diff>")
    doc = out["html"]
    assert "<!DOCTYPE html>" in doc
    assert "https://" not in doc
    assert "<script" not in doc
    assert "Sensor &lt;v2&gt;" in doc
    assert "Price &lt;Diff&gt;" in doc
    assert "(+2.5)" in doc


def test_diff_tables_empty_keys_raises() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        diff_tables(OLD_CSV, NEW_CSV, key_columns=[])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("diff_tables", {"old_data": OLD_CSV, "new_data": NEW_CSV, "key_columns": ["sku"]})
    assert out["counts"]["added"] == 1
