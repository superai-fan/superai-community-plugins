import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    extract_html_tables,
    handle_tool_call,
    table_to_csv,
    table_to_json,
    table_to_markdown,
)
from src.html_table_export import main

SPAN_TABLE = """
<table>
  <caption>Quarterly Metrics</caption>
  <thead>
    <tr><th>Region</th><th>Quarter</th><th>Revenue</th></tr>
  </thead>
  <tbody>
    <tr><td rowspan="2">North</td><td>Q1</td><td>100</td></tr>
    <tr><td>Q2</td><td>120</td></tr>
    <tr><td colspan="2">Total</td><td>220</td></tr>
  </tbody>
</table>
"""


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-html-table-export"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "extract_html_tables",
        "table_to_json",
        "table_to_csv",
        "table_to_markdown",
    }


def test_extract_html_tables_expands_spans():
    res = extract_html_tables(SPAN_TABLE, repeat_merged=True)
    assert res["table_count"] == 1
    tbl = res["tables"][0]
    assert tbl["caption"] == "Quarterly Metrics"
    assert tbl["has_header"] is True
    assert tbl["row_count"] == 4
    assert tbl["col_count"] == 3
    assert tbl["rows"][2] == ["North", "Q2", "120"]
    assert tbl["rows"][3] == ["Total", "Total", "220"]


def test_extract_html_tables_blank_merged():
    res = extract_html_tables(SPAN_TABLE, repeat_merged=False)
    rows = res["tables"][0]["rows"]
    assert rows[2] == ["", "Q2", "120"]
    assert rows[3] == ["Total", "", "220"]


def test_table_to_json_and_duplicate_headers():
    res = table_to_json(SPAN_TABLE)
    assert res["record_count"] == 3
    assert res["records"][0] == {"Region": "North", "Quarter": "Q1", "Revenue": "100"}
    assert res["records"][1]["Region"] == "North"

    dup = table_to_json("<table><tr><th>Val</th><th>Val</th></tr><tr><td>1</td><td>2</td></tr></table>")
    assert dup["headers"] == ["Val", "Val_2"]
    assert dup["records"][0] == {"Val": "1", "Val_2": "2"}


def test_table_to_csv_quotes_commas():
    markup = "<table><tr><th>Item</th><th>Note</th></tr><tr><td>A</td><td>x, y</td></tr></table>"
    res = table_to_csv(markup)
    assert res["csv"] == 'Item,Note\nA,"x, y"\n'


def test_table_to_markdown_escapes_pipes():
    markup = "<table><caption>Pipe Test</caption><tr><th>Cmd</th><th>Desc</th></tr><tr><td>a|b</td><td>Or</td></tr></table>"
    res = table_to_markdown(markup)
    assert "### Pipe Test" in res["markdown"]
    assert "| a\\|b | Or |" in res["markdown"]


def test_handle_tool_call_and_errors():
    out = handle_tool_call("table_to_json", {"html": "<table><tr><th>K</th></tr><tr><td>V</td></tr></table>"})
    assert out["records"] == [{"K": "V"}]

    with pytest.raises(ValueError, match="No <table>"):
        table_to_csv("<p>no table</p>")

    with pytest.raises(ValueError, match="out of range"):
        table_to_json("<table><tr><td>1</td></tr></table>", table_index=2)

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID

    assert main([
        "--tool",
        "table_to_markdown",
        "--args",
        json.dumps({"html": SPAN_TABLE}),
    ]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["row_count"] == 4
