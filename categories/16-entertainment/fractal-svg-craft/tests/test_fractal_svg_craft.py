"""Unit tests for fractal-svg-craft plugin."""

from __future__ import annotations

import xml.etree.ElementTree as ET

import pytest

from src.fractal_svg_craft import (
    PLUGIN_ID,
    TOOL_SPEC,
    expand_lsystem_string,
    handle_tool_call,
    list_fractal_presets,
    render_custom_lsystem,
    render_fractal_preset,
)


def test_expand_koch_growth_exact() -> None:
    res = expand_lsystem_string("F", {"F": "F+F--F+F"}, iterations=2)
    assert res["final_length"] == 36
    assert res["symbol_counts"]["F"] == 16


def test_render_koch_snowflake_valid_svg() -> None:
    res = render_fractal_preset("koch_snowflake", iterations=2, size=300)
    assert res["zero_cdn"] is True
    assert res["segment_count"] == 48  # 3 * 4^2
    assert "<script" not in res["svg"]
    ET.fromstring(res["svg"])


def test_render_dragon_and_sierpinski_and_hilbert() -> None:
    dragon = render_fractal_preset("dragon_curve", iterations=5)
    assert dragon["segment_count"] == 32
    ET.fromstring(dragon["svg"])

    sierp = render_fractal_preset("sierpinski_triangle", iterations=2)
    assert sierp["segment_count"] > 10
    ET.fromstring(sierp["svg"])

    hilb = render_fractal_preset("hilbert_curve", iterations=2)
    assert hilb["segment_count"] == 15
    ET.fromstring(hilb["svg"])


def test_render_fractal_tree_with_branching_stack() -> None:
    tree = render_fractal_preset("fractal_tree", iterations=2)
    assert tree["segment_count"] > 20
    ET.fromstring(tree["svg"])


def test_render_custom_lsystem_square() -> None:
    sq = render_custom_lsystem("F+F+F+F", {}, angle_deg=90, iterations=0, title="Square <Art>")
    assert sq["segment_count"] == 4
    assert "Square &lt;Art&gt;" in sq["svg"]
    ET.fromstring(sq["svg"])


def test_expand_safety_cap_raises() -> None:
    with pytest.raises(ValueError, match="max_len"):
        expand_lsystem_string("F", {"F": "FF"}, iterations=10, max_len=100)


def test_list_presets_catalog() -> None:
    cat = list_fractal_presets()
    assert cat["preset_count"] == 6
    assert "plant_fern" in cat["presets"]


def test_handle_tool_call_and_errors() -> None:
    assert PLUGIN_ID == "superai-fractal-svg-craft"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("render_fractal_preset", {"preset": "koch_snowflake", "iterations": 1})
    assert out["segment_count"] == 12
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    with pytest.raises(ValueError, match="Unknown preset"):
        render_fractal_preset("mandelbrot_missing")
    with pytest.raises(ValueError, match="zero drawable"):
        render_custom_lsystem("+++", {}, angle_deg=90, iterations=0)
