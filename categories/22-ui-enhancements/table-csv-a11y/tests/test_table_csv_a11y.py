"""Unit tests for superai-table-csv-a11y."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_table_accessibility,
    compile_csv_table_html,
    compile_json_table_html,
    handle_tool_call,
    inspect_table_dataset,
)
from src.table_csv_a11y import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-table-csv-a11y"
    assert [t["name"] for t in TOOL_SPEC] == [
        "compile_csv_table_html",
        "compile_json_table_html",
        "audit_table_accessibility",
        "inspect_table_dataset",
    ]


def test_compile_csv_table_html_and_zero_cdn() -> None:
    csv_text = "Region,Revenue,Growth\nNorth,1200,12.5\nSouth,800,6.2\n"
    res = compile_csv_table_html(csv_text, caption="Sales <Q4>", sort_column="Revenue", sort_dir="descending", include_totals=True)
    markup = res["html"]
    assert "<caption>Sales &lt;Q4&gt;</caption>" in markup
    assert 'scope="col"' in markup
    assert 'scope="row"' in markup
    assert 'aria-sort="descending"' in markup
    assert "<tfoot>" in markup
    assert "2,000" in markup
    assert "https://" not in markup
    assert "http://" not in markup


def test_audit_passes_generated_table() -> None:
    res = compile_csv_table_html("Item,Qty\nPen,10\nBook,4\n", caption="Inventory")
    audit = audit_table_accessibility(res["html"])
    assert audit["passed"] is True
    assert audit["score"] == 100


def test_audit_catches_inaccessible_table() -> None:
    bad = "<table><tr><td>A</td><td>B</td></tr></table>"
    audit = audit_table_accessibility(bad)
    rules = {i["rule"] for i in audit["issues"]}
    assert audit["passed"] is False
    assert {"missing-caption", "missing-thead", "missing-th"} <= rules


def test_compile_json_table_html() -> None:
    rows = [{"name": "Ada", "score": 98}, {"name": "Grace", "score": 95}]
    res = compile_json_table_html(rows, caption="Scores", include_totals=True)
    assert res["row_count"] == 2
    assert "193" in res["html"]


def test_inspect_table_dataset() -> None:
    res = inspect_table_dataset(csv_text="name,qty,active\nA,10,true\nB,,false\n")
    by_col = {c["column"]: c for c in res["columns"]}
    assert by_col["qty"]["type"] == "number"
    assert by_col["qty"]["empty_count"] == 1
    assert by_col["active"]["type"] == "boolean"


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        compile_csv_table_html("   ")
    with pytest.raises(ValueError, match="non-empty"):
        compile_json_table_html([])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("inspect_table_dataset", {"rows": [{"a": 1}, {"a": 2}]})
    assert res["row_count"] == 2
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
