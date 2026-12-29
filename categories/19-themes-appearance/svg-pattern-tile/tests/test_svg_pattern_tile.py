"""Unit tests for svg-pattern-tile."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    generate_pattern_def,
    generate_pattern_sheet,
    handle_tool_call,
    list_pattern_types,
    main,
    render_pattern_preview,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-svg-pattern-tile"
    assert {t["name"] for t in TOOL_SPEC} == {
        "generate_pattern_def",
        "generate_pattern_sheet",
        "render_pattern_preview",
        "list_pattern_types",
    }


def test_list_pattern_types() -> None:
    res = list_pattern_types()
    assert res["count"] == 6
    assert {p["type"] for p in res["patterns"]} == {
        "diagonal",
        "crosshatch",
        "dots",
        "stripes_h",
        "stripes_v",
        "chevron",
    }


def test_generate_pattern_def_all_types_valid_xml() -> None:
    for p_type in ("diagonal", "crosshatch", "dots", "stripes_h", "stripes_v", "chevron"):
        out = generate_pattern_def(pattern_type=p_type, pattern_id=f"pat_{p_type}", rotation=15)
        assert out["fill_ref"] == f"url(#pat_{p_type})"
        assert 'patternTransform="rotate(15)"' in out["pattern_xml"]
        root = ET.fromstring(out["pattern_xml"])
        assert root.tag == "pattern"


def test_generate_pattern_sheet_distinct_pairs() -> None:
    sheet = generate_pattern_sheet(["North", "South", "East", "West"])
    assert sheet["count"] == 4
    assert len({e["pattern_type"] for e in sheet["entries"]}) == 4
    assert len({e["bg_color"] for e in sheet["entries"]}) == 4
    ET.fromstring(sheet["defs_xml"])


def test_render_pattern_preview_zero_cdn_and_escaped() -> None:
    res = render_pattern_preview(["A & B", "C <D>"])
    assert res["count"] == 2
    assert "A &amp; B" in res["svg"]
    assert "C &lt;D&gt;" in res["svg"]
    assert "<script" not in res["svg"].lower()
    root = ET.fromstring(res["svg"])
    assert root.tag.endswith("svg")


def test_numeric_pattern_id_prefixed_safely() -> None:
    res = generate_pattern_def(pattern_id="123abc", bg_color="#000", fg_color="#fff")
    assert res["pattern_id"] == "p-123abc"
    assert res["bg_color"] == "#000000"


def test_handle_tool_call_and_cli_roundtrip(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("generate_pattern_sheet", {"series": ["Q1", "Q2"]})
    assert res["count"] == 2
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "list_pattern_types", "--args", "{}"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["count"] == 6


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        generate_pattern_def(pattern_type="waves")
    with pytest.raises(ValueError):
        generate_pattern_def(size=2)
    with pytest.raises(ValueError):
        generate_pattern_def(fg_color="bad")
    with pytest.raises(ValueError):
        generate_pattern_def(opacity=0.0)
    with pytest.raises(ValueError):
        generate_pattern_sheet(series=[])
    with pytest.raises(ValueError):
        render_pattern_preview(series=["A"], swatch_width=10)
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})
