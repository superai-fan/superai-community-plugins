"""Unit tests for sub-color-style plugin."""

from __future__ import annotations

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_subtitle_contrast,
    export_ass_style_line,
    export_vtt_cue_css,
    handle_tool_call,
    recommend_accessible_style,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-sub-color-style"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_subtitle_contrast",
        "recommend_accessible_style",
        "export_vtt_cue_css",
        "export_ass_style_line",
    }


def test_audit_white_on_dark_box_passes_aa_and_aaa() -> None:
    rep = audit_subtitle_contrast(text_color="#FFFFFF", bg_color="#111111", bg_opacity=0.8)
    assert rep["passed"] is True
    assert rep["worst_frame_contrast"] >= 7.0
    assert rep["frames"]["light"]["passes_aaa"] is True


def test_audit_white_no_box_no_outline_fails() -> None:
    rep = audit_subtitle_contrast(text_color="#FFFFFF", bg_color="#000000", bg_opacity=0.0, outline_px=0.0)
    assert rep["passed"] is False
    assert rep["frames"]["light"]["passes_aa"] is False
    assert len(rep["issues"]) >= 1


def test_audit_outlined_style_passes_via_outline() -> None:
    rep = audit_subtitle_contrast(
        text_color="#FFFFFF",
        bg_opacity=0.0,
        outline_color="#000000",
        outline_px=3.0,
    )
    assert rep["passed"] is True
    assert rep["outline_contrast_ratio"] >= 20.0


def test_recommend_accessible_style_catalog_and_single() -> None:
    cat = recommend_accessible_style()
    assert cat["preset_count"] == 4
    single = recommend_accessible_style("high_contrast_yellow")
    assert single["audit"]["passed"] is True


def test_export_vtt_cue_css_format() -> None:
    res = export_vtt_cue_css(text_color="#FFE047", bg_color="#111111", bg_opacity=0.8, outline_px=2.0)
    assert "::cue" in res["css"]
    assert "rgba(17, 17, 17, 0.80)" in res["css"]
    assert "text-shadow:" in res["css"]


def test_export_ass_style_line_bgr_alpha() -> None:
    res = export_ass_style_line(
        style_name="Main",
        text_color="#FF8800",
        bg_color="#000000",
        bg_opacity=0.5,
    )
    # #FF8800 -> BGR 0088FF, opaque AA=00
    assert "&H000088FF" in res["style_line"]
    assert res["border_style"] == 3


def test_handle_tool_call_and_errors() -> None:
    out = handle_tool_call("recommend_accessible_style", {"preset": "netflix_box"})
    assert out["preset"] == "netflix_box"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="Invalid hex color"):
        audit_subtitle_contrast(text_color="not-a-color")
    with pytest.raises(ValueError, match="bg_opacity"):
        audit_subtitle_contrast(bg_opacity=1.5)
