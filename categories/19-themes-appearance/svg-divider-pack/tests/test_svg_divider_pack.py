"""Unit tests for svg-divider-pack."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    export_divider_pack_css,
    generate_divider,
    generate_divider_pack,
    handle_tool_call,
    list_divider_styles,
    main,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-svg-divider-pack"
    assert {t["name"] for t in TOOL_SPEC} == {
        "generate_divider",
        "generate_divider_pack",
        "export_divider_pack_css",
        "list_divider_styles",
    }


def test_list_divider_styles() -> None:
    res = list_divider_styles()
    assert res["count"] == 6
    assert {s["style"] for s in res["styles"]} == {
        "zigzag",
        "scallop",
        "bracket",
        "chevron",
        "slant_split",
        "steps",
    }


def test_generate_divider_all_styles_valid_xml() -> None:
    for style in ("zigzag", "scallop", "bracket", "chevron", "slant_split", "steps"):
        out = generate_divider(style=style, width=960, height=80, fill_color="#0ea5e9", bg_color="#fff", flip_y=True)
        assert out["style"] == style
        assert "scale(1,-1)" in out["svg"]
        assert "<script" not in out["svg"].lower()
        root = ET.fromstring(out["svg"])
        assert root.attrib["viewBox"] == "0 0 960 80"


def test_generate_divider_pack_bundles_all_six() -> None:
    pack = generate_divider_pack(fill_color="#0f172a")
    assert pack["count"] == 6
    for svg_text in pack["dividers"].values():
        ET.fromstring(svg_text)


def test_export_divider_pack_css_zero_cdn() -> None:
    res = export_divider_pack_css(style="chevron", class_name="hero sep!", fill_color="#6366f1")
    assert res["class_name"] == "hero-sep"
    assert res["data_uri"].startswith("data:image/svg+xml;charset=utf-8,")
    assert "cdn." not in res["css"]
    assert "mask:" in res["css"]


def test_generate_divider_flip_x_and_shorthand_hex() -> None:
    res = generate_divider(style="steps", flip_x=True, fill_color="#38f", repeat=6)
    assert res["fill_color"] == "#3388ff"
    assert "scale(-1,1)" in res["svg"]


def test_handle_tool_call_and_cli_roundtrip(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("generate_divider", {"style": "bracket"})
    assert res["style"] == "bracket"
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "list_divider_styles", "--args", "{}"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["count"] == 6


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        generate_divider(style="spiral")
    with pytest.raises(ValueError):
        generate_divider(width=20)
    with pytest.raises(ValueError):
        generate_divider(repeat=1)
    with pytest.raises(ValueError):
        generate_divider(fill_color="bad-hex")
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})
