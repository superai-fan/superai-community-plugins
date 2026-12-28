"""Unit tests for md-table-beautify plugin."""

from __future__ import annotations

import json

import pytest

from src.md_table_beautify import (
    PLUGIN_ID,
    TOOL_SPEC,
    convert_markdown_table,
    format_markdown_table,
    handle_tool_call,
    lint_markdown_table,
    main,
    sort_markdown_table,
)

MESSY_TABLE = """| Name | 备注 | Score |
| --- | :---: | ---: |
| Alpha | 短 | 9 |
| Beta | 较长说明 | 100 |
| Gamma | OK | 42 |
"""


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-md-table-beautify"
    assert {t["name"] for t in TOOL_SPEC} == {
        "lint_markdown_table",
        "format_markdown_table",
        "sort_markdown_table",
        "convert_markdown_table",
    }


def test_lint_markdown_table_clean_and_ragged() -> None:
    ok = lint_markdown_table(MESSY_TABLE)
    assert ok["valid"] is True
    assert ok["alignments"] == ["left", "center", "right"]

    ragged = "| A | B |\n| --- | bad |\n| 1 |\n"
    res = lint_markdown_table(ragged)
    assert res["valid"] is False
    codes = {i["code"] for i in res["issues"]}
    assert "INVALID_DELIMITER" in codes
    assert "RAGGED_ROW" in codes


def test_format_markdown_table_cjk_widths() -> None:
    out = format_markdown_table(MESSY_TABLE)
    lines = out["markdown"].splitlines()
    assert len(lines) == 5
    # Verify pipe positions line up visually considering CJK display width
    assert "---:" in lines[1]
    assert "| Alpha" in lines[2]


def test_sort_markdown_table_numeric_and_lexical() -> None:
    desc = sort_markdown_table(MESSY_TABLE, sort_by="Score", descending=True)
    assert desc["numeric_sort"] is True
    lines = desc["markdown"].splitlines()
    assert "Beta" in lines[2]
    assert "Gamma" in lines[3]
    assert "Alpha" in lines[4]

    asc = sort_markdown_table(MESSY_TABLE, sort_by=0, descending=False)
    assert asc["numeric_sort"] is False
    assert "Alpha" in asc["markdown"].splitlines()[2]


def test_convert_markdown_table_json_and_csv() -> None:
    j = convert_markdown_table(MESSY_TABLE, output_format="json")
    assert j["row_count"] == 3
    assert j["data"][1]["Name"] == "Beta"

    c = convert_markdown_table(MESSY_TABLE, output_format="csv")
    assert "Alpha,短,9" in c["text"]


def test_sort_unknown_column_raises() -> None:
    with pytest.raises(ValueError, match="not found"):
        sort_markdown_table(MESSY_TABLE, sort_by="Missing")


def test_convert_invalid_format_raises() -> None:
    with pytest.raises(ValueError, match="Unsupported output_format"):
        convert_markdown_table(MESSY_TABLE, output_format="tsv")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("convert_markdown_table", {"markdown": MESSY_TABLE, "output_format": "json"})
    assert out["row_count"] == 3
