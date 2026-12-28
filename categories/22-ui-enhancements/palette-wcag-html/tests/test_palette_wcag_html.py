"""Unit tests for superai-palette-wcag-html."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_spec_contrast,
    build_swatch_spec,
    convert_color_formats,
    handle_tool_call,
    render_palette_spec_html,
)
from src.palette_wcag_html import main


def _sample_groups() -> dict:
    return {
        "Brand": {"primary": "#2563eb", "accent": "#0f766e"},
        "Status": {"warning": "#fef08a", "danger": "#b91c1c"},
    }


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-palette-wcag-html"
    assert [t["name"] for t in TOOL_SPEC] == [
        "convert_color_formats",
        "build_swatch_spec",
        "audit_spec_contrast",
        "render_palette_spec_html",
    ]


def test_convert_color_formats() -> None:
    res = convert_color_formats("#2563eb")
    assert res["hex"] == "#2563eb"
    assert res["rgb"] == "rgb(37, 99, 235)"
    assert res["hsl"].startswith("hsl(")
    assert res["oklch"].startswith("oklch(")
    assert 0.0 < res["luminance"] < 1.0


def test_build_swatch_spec_best_ink() -> None:
    res = build_swatch_spec(_sample_groups())
    assert res["token_count"] == 4
    warn_sw = [s for s in res["groups"]["Status"] if s["token"] == "warning"][0]
    assert warn_sw["best_ink"] == "#0f172a"
    danger_sw = [s for s in res["groups"]["Status"] if s["token"] == "danger"][0]
    assert danger_sw["best_ink"] == "#ffffff"


def test_audit_spec_contrast() -> None:
    res = audit_spec_contrast(_sample_groups(), min_ratio=4.5)
    assert res["all_pass"] is True
    assert res["failing_count"] == 0


def test_render_palette_spec_html_zero_js_zero_cdn() -> None:
    res = render_palette_spec_html(_sample_groups(), title="Brand <Spec>")
    markup = res["html"]
    assert res["zero_js"] is True
    assert "Brand &lt;Spec&gt;" in markup
    assert "<script" not in markup
    assert "@media print" in markup
    assert "oklch(" in markup
    assert "https://" not in markup
    assert "http://" not in markup


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="Invalid hex"):
        convert_color_formats("blue")
    with pytest.raises(ValueError, match="non-empty"):
        build_swatch_spec({})


def test_shorthand_hex_support() -> None:
    res = convert_color_formats("#fff")
    assert res["hex"] == "#ffffff"
    assert res["luminance"] == 1.0


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("convert_color_formats", {"hex_color": "#000000"})
    assert res["luminance"] == 0.0
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
