"""Unit tests for superai-aria-table-audit."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_data_table,
    audit_sortable_headers,
    check_cell_associations,
    generate_aria_grid_report,
    handle_tool_call,
)
from src.aria_table_audit import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-aria-table-audit"
    assert [t["name"] for t in TOOL_SPEC] == [
        "audit_data_table",
        "audit_sortable_headers",
        "check_cell_associations",
        "generate_aria_grid_report",
    ]


def test_audit_data_table_clean() -> None:
    markup = (
        '<div role="region" aria-label="Sales" tabindex="0">'
        "<table><caption>Sales</caption><thead><tr><th scope='col'>Region</th></tr></thead>"
        "<tbody><tr><td>North</td></tr></tbody></table></div>"
    )
    res = audit_data_table(markup)
    assert res["passed"] is True
    assert res["score"] == 100


def test_audit_data_table_flags_nested_and_missing() -> None:
    markup = "<table><tr><td><table><tr><td>Inner</td></tr></table></td></tr></table>"
    res = audit_data_table(markup)
    rules = {i["rule"] for i in res["issues"]}
    assert res["passed"] is False
    assert {"nested-table", "missing-caption", "missing-thead", "missing-th"} <= rules


def test_audit_sortable_headers() -> None:
    good = "<table><thead><tr><th scope='col' aria-sort='ascending'><button>Name</button></th></tr></thead></table>"
    assert audit_sortable_headers(good)["passed"] is True

    bad = "<table><thead><tr><th aria-sort='up'>A</th><th aria-sort='ascending'>B</th><th aria-sort='descending'>C</th></tr></thead></table>"
    res = audit_sortable_headers(bad)
    rules = {i["rule"] for i in res["issues"]}
    assert {"invalid-aria-sort", "sort-header-missing-button", "multiple-active-sorts"} <= rules


def test_check_cell_associations() -> None:
    good = "<table><tr><th id='h1' scope='col'>Name</th></tr><tr><td headers='h1'>Ada</td></tr></table>"
    assert check_cell_associations(good)["passed"] is True

    bad = "<table><tr><th id='h1' colspan='2'>Group</th></tr><tr><td headers='ghost'>X</td></tr></table>"
    res = check_cell_associations(bad)
    assert any(i["rule"] == "broken-cell-header-ref" for i in res["issues"])


def test_complex_table_missing_headers_warning() -> None:
    markup = "<table><thead><tr><th colspan='2'>Span</th></tr></thead><tbody><tr><td>1</td><td>2</td></tr></tbody></table>"
    res = check_cell_associations(markup)
    assert any(i["rule"] == "complex-table-missing-headers" for i in res["issues"])


def test_generate_aria_grid_report_and_empty_error() -> None:
    rep = generate_aria_grid_report("<table><tr><td>Only</td></tr></table>")
    assert rep["passed"] is False
    with pytest.raises(ValueError, match="non-empty"):
        audit_data_table("   ")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("audit_data_table", {"html": "<table><caption>T</caption><thead><tr><th scope='col'>A</th></tr></thead></table>"})
    assert res["passed"] is True
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
