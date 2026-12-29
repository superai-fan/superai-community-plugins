"""Unit tests for tool-output-trim."""

from __future__ import annotations

import pytest

from src.tool_output_trim import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    trim_auto,
    trim_json_payload,
    trim_log_output,
    trim_markdown_table,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-tool-output-trim"
    assert len(TOOL_SPEC) == 4


def test_trim_json_payload_preserves_structure_and_markers() -> None:
    big = {
        "items": [{"id": i, "text": "x" * 200} for i in range(20)],
        "meta": {"a": {"b": {"c": {"d": 1}}}},
    }
    res = trim_json_payload(big, max_list_items=4, max_dict_keys=10, max_string_chars=60, max_depth=3)
    assert res["tokens_after"] < res["tokens_before"]
    assert res["stats"]["omitted_items"] == 16
    assert res["stats"]["truncated_strings"] > 0
    assert "items omitted" in str(res["trimmed"]["items"])


def test_trim_json_payload_omits_extra_dict_keys() -> None:
    wide = {f"k{i}": i for i in range(15)}
    res = trim_json_payload(wide, max_dict_keys=5)
    assert res["stats"]["omitted_keys"] == 10
    assert "__omitted_keys__" in res["trimmed"]


def test_trim_log_output_keeps_errors() -> None:
    lines = [f"INFO line {i}" for i in range(30)]
    lines[12] = "ERROR database timeout"
    lines[18] = "WARN retrying connection"
    res = trim_log_output("\n".join(lines), max_lines=10, head_lines=2, tail_lines=2)
    assert res["truncated"] is True
    assert "ERROR database timeout" in res["trimmed"]
    assert "WARN retrying connection" in res["trimmed"]
    assert res["error_lines_kept"] == 2


def test_trim_markdown_table() -> None:
    rows = ["| id | val |", "| --- | --- |"] + [f"| {i} | row-{i} |" for i in range(15)]
    res = trim_markdown_table("\n".join(rows), head_rows=2, tail_rows=2)
    assert res["truncated"] is True
    assert res["omitted_rows"] == 11
    assert "| id | val |" in res["trimmed"]
    assert "row-14" in res["trimmed"]


def test_trim_auto_detects_formats() -> None:
    j = trim_auto({"nums": list(range(50))}, max_tokens=100)
    assert j["format"] == "json"
    tbl = "\n".join(["| a | b |", "| --- | --- |"] + [f"| {i} | x |" for i in range(10)])
    t = trim_auto(tbl, max_tokens=100)
    assert t["format"] == "markdown_table"
    lg = trim_auto("\n".join(f"line {i}" for i in range(40)), max_tokens=120)
    assert lg["format"] == "log"


def test_invalid_log_input_raises() -> None:
    with pytest.raises(ValueError, match="string"):
        trim_log_output(123)  # type: ignore[arg-type]


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("trim_json_payload", {"payload": {"arr": list(range(10))}, "max_list_items": 3})
    assert res["plugin_id"] == PLUGIN_ID
    assert res["stats"]["omitted_items"] == 7
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
