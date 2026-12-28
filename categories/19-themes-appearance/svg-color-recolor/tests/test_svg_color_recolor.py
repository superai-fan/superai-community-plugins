"""Unit tests for svg-color-recolor."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    extract_svg_colors,
    generate_theme_variants,
    handle_tool_call,
    lint_svg_hardcoded_colors,
    main,
    recolor_svg,
)


SAMPLE_SVG = """
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
  <rect width="24" height="24" fill="#fff"/>
  <path d="M4 12h16" stroke="#111827" stroke-width="2"/>
  <circle cx="12" cy="12" r="4" style="fill: rgb(79, 70, 229); stroke: black"/>
</svg>
"""


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-svg-color-recolor"
    assert {t["name"] for t in TOOL_SPEC} == {
        "extract_svg_colors",
        "recolor_svg",
        "generate_theme_variants",
        "lint_svg_hardcoded_colors",
    }


def test_extract_svg_colors_normalizes_hex_rgb_and_named() -> None:
    res = extract_svg_colors(SAMPLE_SVG)
    hexes = {c["hex"] for c in res["colors"]}
    assert hexes == {"#ffffff", "#111827", "#4f46e5", "#000000"}
    assert res["total_occurrences"] == 4
    assert res["has_current_color"] is False


def test_recolor_svg_swaps_attrs_and_inline_styles() -> None:
    res = recolor_svg(SAMPLE_SVG, {"#fff": "#0f172a", "#4f46e5": "#06b6d4", "black": "currentColor"})
    assert res["replacement_count"] == 3
    out = res["svg"]
    assert "#0f172a" in out
    assert "#06b6d4" in out
    assert "currentColor" in out
    ET.fromstring(out)


def test_generate_theme_variants_creates_four_valid_svgs() -> None:
    res = generate_theme_variants(SAMPLE_SVG, brand_hex="#0ea5e9", dark_ink="#f1f5f9")
    assert set(res["variants"].keys()) == {"light", "dark", "mono", "brand"}
    assert "#f1f5f9" in res["variants"]["dark"]
    assert "currentColor" in res["variants"]["mono"]
    assert "#0ea5e9" in res["variants"]["brand"]
    for svg_text in res["variants"].values():
        ET.fromstring(svg_text)


def test_lint_svg_hardcoded_colors_flags_issues() -> None:
    bad = lint_svg_hardcoded_colors(SAMPLE_SVG, max_unique_colors=2)
    codes = {f["code"] for f in bad["findings"]}
    assert bad["theme_ready"] is False
    assert "no_current_color" in codes
    assert "too_many_unique_colors" in codes
    assert "extreme_hardcoded_color" in codes
    good = lint_svg_hardcoded_colors('<svg xmlns="http://www.w3.org/2000/svg"><path stroke="currentColor"/></svg>')
    assert good["theme_ready"] is True


def test_sanitizes_unsafe_tags_and_event_handlers() -> None:
    dirty = '<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"><script>x</script><rect fill="#111"/></svg>'
    res = recolor_svg(dirty, {"#111": "#222"})
    assert "<script" not in res["svg"].lower()
    assert "onload" not in res["svg"].lower()


def test_handle_tool_call_and_cli_roundtrip(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("extract_svg_colors", {"svg": SAMPLE_SVG})
    assert res["unique_count"] == 4
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "lint_svg_hardcoded_colors", "--args", json.dumps({"svg": SAMPLE_SVG})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["unique_colors"] == 4


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        extract_svg_colors("")
    with pytest.raises(ValueError):
        extract_svg_colors('<!DOCTYPE svg><svg xmlns="http://www.w3.org/2000/svg"/>')
    with pytest.raises(ValueError):
        extract_svg_colors("<div/>")
    with pytest.raises(ValueError):
        recolor_svg(SAMPLE_SVG, {})
    with pytest.raises(ValueError):
        recolor_svg(SAMPLE_SVG, {"not-a-color": "#fff"})
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})
