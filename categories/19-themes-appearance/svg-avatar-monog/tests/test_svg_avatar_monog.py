"""Unit tests for svg-avatar-monog."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    extract_initials,
    generate_avatar_batch,
    generate_monogram_avatar,
    handle_tool_call,
    main,
    pick_avatar_colors,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-svg-avatar-monog"
    assert {t["name"] for t in TOOL_SPEC} == {
        "generate_monogram_avatar",
        "extract_initials",
        "pick_avatar_colors",
        "generate_avatar_batch",
    }


def test_extract_initials_latin_and_cjk() -> None:
    assert extract_initials("Ada Lovelace")["initials"] == "AL"
    assert extract_initials("grace-hopper")["initials"] == "GH"
    assert extract_initials("alice")["initials"] == "AL"
    assert extract_initials("王小明")["initials"] == "小明"
    assert extract_initials("张伟")["initials"] == "张伟"
    assert extract_initials("   ")["initials"] == "?"


def test_pick_avatar_colors_deterministic_and_aa() -> None:
    c1 = pick_avatar_colors("Linus", palette_name="vibrant")
    c2 = pick_avatar_colors("linus", palette_name="vibrant")
    assert c1 == c2
    assert c1["passes_aa"] is True
    assert c1["contrast_ratio"] >= 4.5
    pastel = pick_avatar_colors("Maya", palette_name="pastel")
    assert pastel["foreground"] == "#0f172a"
    assert pastel["passes_aa"] is True


def test_generate_monogram_avatar_all_shapes_valid_xml() -> None:
    for shape in ("circle", "squircle", "rounded", "square"):
        res = generate_monogram_avatar("Grace Hopper", size=64, shape=shape, border_color="#fff", border_width=2)
        assert res["initials"] == "GH"
        assert 'role="img"' in res["svg"]
        assert "<title>Grace Hopper</title>" in res["svg"]
        assert "<script" not in res["svg"].lower()
        root = ET.fromstring(res["svg"])
        assert root.attrib["width"] == "64"


def test_generate_monogram_avatar_escapes_special_chars() -> None:
    res = generate_monogram_avatar("A&B <Test>")
    assert "&amp;" in res["svg"]
    assert "&lt;Test&gt;" in res["svg"]
    ET.fromstring(res["svg"])


def test_generate_avatar_batch_zero_cdn_html() -> None:
    batch = generate_avatar_batch(["Ada Lovelace", "王小明", "Alan Turing"], shape="squircle")
    assert batch["count"] == 3
    assert "cdn." not in batch["preview_html"]
    assert "<script" not in batch["preview_html"].lower()
    assert "小明" in batch["preview_html"]


def test_handle_tool_call_and_cli_roundtrip(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("extract_initials", {"name": "陈思远"})
    assert res["script"] == "cjk"
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "generate_monogram_avatar", "--args", '{"name": "Ada"}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["initials"] == "AD"


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        generate_monogram_avatar("Ada", shape="hexagon")
    with pytest.raises(ValueError):
        generate_monogram_avatar("Ada", size=8)
    with pytest.raises(ValueError):
        pick_avatar_colors("Ada", palette_name="unknown")
    with pytest.raises(ValueError):
        pick_avatar_colors("Ada", palette=[])
    with pytest.raises(ValueError):
        generate_avatar_batch([])
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})
