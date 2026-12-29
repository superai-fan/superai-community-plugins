"""Unit tests for svg-wave-divider."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    export_divider_css,
    generate_layered_waves,
    generate_organic_blob,
    generate_wave_divider,
    handle_tool_call,
    main,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-svg-wave-divider"
    assert {t["name"] for t in TOOL_SPEC} == {
        "generate_wave_divider",
        "generate_layered_waves",
        "generate_organic_blob",
        "export_divider_css",
    }


def test_generate_wave_divider_is_deterministic_and_valid_xml() -> None:
    first = generate_wave_divider(style="wave", fill_color="#0ea5e9", seed=99, flip_y=True)
    second = generate_wave_divider(style="wave", fill_color="#0ea5e9", seed=99, flip_y=True)
    assert first["svg"] == second["svg"]
    assert "C" in first["path_d"]
    assert "scale(1,-1)" in first["svg"]
    root = ET.fromstring(first["svg"])
    assert root.tag.endswith("svg")
    assert "<script" not in first["svg"].lower()


def test_all_wave_styles_render_valid_svg() -> None:
    for style in ("wave", "curve", "tilt", "peaks"):
        res = generate_wave_divider(style=style, width=800, height=120, bg_color="#fff")
        assert res["style"] == style
        root = ET.fromstring(res["svg"])
        assert root.attrib["viewBox"] == "0 0 800 120"
        assert "#ffffff" in res["svg"]


def test_generate_layered_waves_single_and_multi_palette() -> None:
    multi = generate_layered_waves(layers=4, palette=["#0f172a", "#3b82f6", "#38bdf8"])
    assert multi["layer_count"] == 4
    assert multi["svg"].count("<path ") == 4
    root = ET.fromstring(multi["svg"])
    assert root.tag.endswith("svg")
    single = generate_layered_waves(layers=3, palette=["#4f46e5"])
    assert len({layer["color"] for layer in single["layers"]}) == 3


def test_generate_organic_blob_gradient_and_stroke() -> None:
    res = generate_organic_blob(
        size=320,
        points=7,
        irregularity=0.3,
        palette=["#f43f5e", "#f59e0b"],
        stroke_color="#111827",
        stroke_width=2.0,
        seed=12,
    )
    assert "linearGradient" in res["svg"]
    assert 'stroke="#111827"' in res["svg"]
    assert res["path_d"].endswith("Z")
    root = ET.fromstring(res["svg"])
    assert root.attrib["width"] == "320"


def test_export_divider_css_contains_zero_cdn_data_uri() -> None:
    res = export_divider_css(class_name="hero wave!", style="curve", fill_color="#6366f1")
    assert res["class_name"] == "hero-wave"
    assert res["data_uri"].startswith("data:image/svg+xml;charset=utf-8,")
    assert "cdn." not in res["css"]
    assert "mask:" in res["css"]
    assert ".hero-wave--mask" in res["css"]


def test_handle_tool_call_and_cli_roundtrip(capsys: pytest.CaptureFixture[str]) -> None:
    blob = handle_tool_call("generate_organic_blob", {"seed": 3, "points": 6, "palette": ["#10b981"]})
    assert "#10b981" in blob["svg"]
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "generate_wave_divider", "--args", '{"style": "tilt", "height": 80}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["height"] == 80


def test_invalid_parameters_raise_value_error() -> None:
    with pytest.raises(ValueError):
        generate_wave_divider(style="zigzag")
    with pytest.raises(ValueError):
        generate_wave_divider(fill_color="not-hex")
    with pytest.raises(ValueError):
        generate_layered_waves(layers=1)
    with pytest.raises(ValueError):
        generate_organic_blob(points=2)
    with pytest.raises(ValueError):
        generate_organic_blob(irregularity=0.9)
    with pytest.raises(ValueError):
        handle_tool_call("missing_tool", {})
