"""Tests for superai-html-table-csv."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

SPAN_HTML = """
<table id="sales">
  <caption>Quarterly Revenue</caption>
  <thead>
    <tr><th>Group</th><th colspan="2">Metrics</th></tr>
  </thead>
  <tbody>
    <tr><td rowspan="2">Core</td><td>Q1</td><td>100</td></tr>
    <tr><td>Q2</td><td>125</td></tr>
  </tbody>
</table>
"""


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id",
        "slug",
        "name_en",
        "name_zh",
        "version",
        "category",
        "execution_mode",
        "compat",
        "license",
        "intent_tags",
        "summary_en",
        "summary_zh",
        "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-html-table-csv"
    assert manifest["slug"] == "html-table-csv"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert len(TOOL_SPEC) == 5
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_extract_html_tables_expands_spans() -> None:
    resp = handle_tool("extract_html_tables", {"html": SPAN_HTML})
    assert resp["ok"] is True
    tbl = resp["result"]["tables"][0]
    assert tbl["caption"] == "Quarterly Revenue"
    assert tbl["row_count"] == 3
    assert tbl["col_count"] == 3
    assert tbl["span_cell_count"] == 2
    assert tbl["rows"][0] == ["Group", "Metrics", "Metrics"]
    assert tbl["rows"][2] == ["Core", "Q2", "125"]


def test_extract_html_tables_blank_fill_spans() -> None:
    resp = handle_tool("extract_html_tables", {"html": SPAN_HTML, "fill_spans": False})
    assert resp["ok"] is True
    rows = resp["result"]["tables"][0]["rows"]
    assert rows[0] == ["Group", "Metrics", ""]
    assert rows[2] == ["", "Q2", "125"]


def test_table_to_csv_and_tsv() -> None:
    csv_resp = handle_tool("table_to_csv", {"html": SPAN_HTML})
    assert csv_resp["ok"] is True
    assert "Core,Q2,125" in csv_resp["result"]["csv"]

    tsv_resp = handle_tool("table_to_csv", {"html": SPAN_HTML, "delimiter": "\t"})
    assert tsv_resp["ok"] is True
    assert "Core\tQ2\t125" in tsv_resp["result"]["csv"]


def test_table_to_json_dedupes_headers() -> None:
    resp = handle_tool("table_to_json", {"html": SPAN_HTML})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["headers"] == ["Group", "Metrics", "Metrics_2"]
    assert res["record_count"] == 2
    assert res["records"][1] == {"Group": "Core", "Metrics": "Q2", "Metrics_2": "125"}


def test_table_to_markdown() -> None:
    resp = handle_tool("table_to_markdown", {"html": SPAN_HTML})
    assert resp["ok"] is True
    md = resp["result"]["markdown"]
    assert "| Group | Metrics | Metrics |" in md
    assert "| --- | --- | --- |" in md
    assert "| Core | Q2 | 125 |" in md


def test_table_extract_summary_and_no_table() -> None:
    summ = handle_tool("table_extract_summary", {"html": SPAN_HTML})
    assert summ["ok"] is True
    assert summ["result"]["table_count"] == 1
    assert summ["result"]["tables"][0]["span_cell_count"] == 2

    assert handle_tool("table_to_csv", {"html": "<p>No table</p>"})["ok"] is False


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("extract_html_tables", {"html": 42})["ok"] is False
    assert handle_tool("table_to_csv", {"html": SPAN_HTML, "delimiter": "::"})["ok"] is False
    assert handle_tool("table_to_csv", {"html": SPAN_HTML, "table_index": 3})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "table_to_markdown", "--args", json.dumps({"html": SPAN_HTML})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert main(["--tool", "table_to_markdown", "--args", "{bad"]) == 1
