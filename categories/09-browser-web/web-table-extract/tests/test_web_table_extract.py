"""Tests for web-table-extract plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import web_table_extract as mod  # noqa: E402

SPAN_TABLE = """
<table>
  <caption>Quarterly Summary</caption>
  <thead>
    <tr><th>Region</th><th>Amount</th><th>Active</th><th>Date</th><th>Site</th></tr>
  </thead>
  <tbody>
    <tr><td rowspan="2">North</td><td>1,200.50</td><td>true</td><td>2026-01-15</td><td>https://example.com</td></tr>
    <tr><td>800</td><td>false</td><td>2026-02-01</td><td>https://example.org</td></tr>
    <tr><td colspan="2">Total</td><td>yes</td><td>2026-03-01</td><td>n/a</td></tr>
  </tbody>
</table>
"""


def test_extract_table_spans_and_types() -> None:
    res = mod.handle_tool("extract_tables", {"html": SPAN_TABLE})
    assert res["ok"] is True
    assert res["result"]["table_count"] == 1
    tbl = res["result"]["tables"][0]
    assert tbl["caption"] == "Quarterly Summary"
    assert tbl["row_count"] == 3
    assert tbl["rows"][1][0] == "North"
    assert tbl["rows"][2][0] == "Total"
    assert tbl["rows"][2][1] == "Total"
    assert tbl["column_types"]["Region"] == "string"
    assert tbl["column_types"]["Active"] == "boolean"
    assert tbl["column_types"]["Date"] == "date"
    assert tbl["column_types"]["Site"] == "url"


def test_header_normalization_and_dedup() -> None:
    html_doc = "<table><tr><th>User Name</th><th>User Name</th><th></th></tr><tr><td>Ada</td><td>Grace</td><td>1</td></tr></table>"
    res = mod.handle_tool("extract_tables", {"html": html_doc, "snake_case_headers": True})
    assert res["ok"] is True
    assert res["result"]["tables"][0]["headers"] == ["user_name", "user_name_2", "column_3"]


def test_table_to_csv_safe_escaping() -> None:
    html_doc = "<table><tr><th>Formula</th><th>Note</th></tr><tr><td>=1+1</td><td>ok | pipe</td></tr></table>"
    csv_res = mod.handle_tool("table_to_format", {"html": html_doc, "format": "csv", "safe_csv": True})
    assert csv_res["ok"] is True
    assert "'=1+1" in csv_res["result"]["output"]

    md_res = mod.handle_tool("table_to_format", {"html": html_doc, "format": "markdown"})
    assert md_res["ok"] is True
    assert "ok \\| pipe" in md_res["result"]["output"]

    js_res = mod.handle_tool("table_to_format", {"html": html_doc, "format": "json"})
    assert js_res["ok"] is True
    assert json.loads(js_res["result"]["output"])[0]["Formula"] == "=1+1"


def test_nested_tables_extracted_separately() -> None:
    nested = (
        "<table><tr><td>Outer</td><td>"
        "<table><tr><th>Inner</th></tr><tr><td>Val</td></tr></table>"
        "</td></tr></table>"
    )
    res = mod.handle_tool("extract_tables", {"html": nested})
    assert res["ok"] is True
    assert res["result"]["table_count"] == 2


def test_infer_column_types_tool() -> None:
    res = mod.handle_tool(
        "infer_column_types",
        {
            "headers": ["int_col", "mixed_num", "empty_col"],
            "rows": [["1", "2", ""], ["3", "4.5", "-"]],
        },
    )
    assert res["ok"] is True
    assert res["result"] == {"int_col": "integer", "mixed_num": "float", "empty_col": "null"}


def test_errors_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("table_to_format", {"html": "<p>none</p>", "table_index": 0})["ok"] is False
    assert mod.handle_tool("table_to_format", {"html": "<table><tr><th>A</th></tr><tr><td>1</td></tr></table>", "format": "xml"})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == mod.PLUGIN_ID

    rc = mod.main(["--tool", "extract_tables", "--args", json.dumps({"html": "<table><tr><th>K</th></tr><tr><td>V</td></tr></table>"})])
    assert rc == 0
    assert json.loads(capsys.readouterr().out)["result"]["table_count"] == 1


def test_manifest_valid() -> None:
    manifest = json.loads((Path(__file__).resolve().parents[1] / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
