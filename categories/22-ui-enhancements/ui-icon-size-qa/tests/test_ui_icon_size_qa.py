import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_icon_text_pairs,
    check_svg_scaling_ratio,
    export_icon_alignment_css,
    handle_tool_call,
    recommend_optical_icon_size,
)
from src.ui_icon_size_qa import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-ui-icon-size-qa"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_icon_text_pairs",
        "recommend_optical_icon_size",
        "check_svg_scaling_ratio",
        "export_icon_alignment_css",
    }


def test_recommend_optical_icon_size():
    rec = recommend_optical_icon_size(font_px=14, line_height_px=20, style="outline")
    assert rec["recommended_icon_px"] == 16
    assert rec["recommended_gap_px"] == 6
    assert "inline-flex" in rec["css"]

    solid = recommend_optical_icon_size(font_px=16, line_height_px=24, style="solid")
    assert solid["recommended_icon_px"] in {16, 18}


def test_check_svg_scaling_ratio():
    exact = check_svg_scaling_ratio(24, 24, 24, 24)
    assert exact["passed"] is True
    assert exact["clean_pixel_grid"] is True

    distorted = check_svg_scaling_ratio(24, 24, 24, 18)
    assert distorted["passed"] is False
    assert distorted["aspect_distortion_pct"] > 20.0

    frac = check_svg_scaling_ratio(24, 24, 17, 17)
    assert frac["clean_pixel_grid"] is False
    assert any("Fractional" in i for i in frac["issues"])


def test_audit_icon_text_pairs_clean():
    res = audit_icon_text_pairs([
        {
            "name": "nav-item",
            "font_px": 14,
            "line_height_px": 20,
            "icon_px": 16,
            "viewbox_px": 24,
            "stroke_px": 2,
            "gap_px": 6,
            "align": "flex-center",
        }
    ])
    assert res["summary"]["passed"] is True
    assert res["summary"]["errors"] == 0
    assert res["summary"]["warnings"] == 0


def test_audit_icon_text_pairs_flags_issues():
    res = audit_icon_text_pairs([
        {
            "name": "bad-btn",
            "font_px": 14,
            "line_height_px": 18,
            "icon_px": 27,
            "viewbox_px": 24,
            "stroke_px": 3,
            "gap_px": 2,
            "align": "baseline",
        },
        {
            "name": "tiny",
            "font_px": 20,
            "icon_px": 12,
            "viewbox_px": 24,
            "stroke_px": 1,
            "gap_px": 30,
        },
    ])
    rules = {i["rule"] for i in res["issues"]}
    assert "icon-too-large" in rules
    assert "icon-exceeds-line-height" in rules
    assert "icon-off-grid" in rules
    assert "gap-too-cramped" in rules
    assert "stroke-too-heavy" in rules
    assert "vertical-align-baseline-drift" in rules
    assert "icon-too-small" in rules
    assert "stroke-too-thin" in rules
    assert "gap-too-wide" in rules
    assert res["summary"]["passed"] is False


def test_export_icon_alignment_css():
    res = export_icon_alignment_css([12, 16, 24])
    assert ".icon-inline" in res["css"]
    assert ".icon-16 { width: 16px; height: 16px; }" in res["css"]


def test_handle_tool_call_and_errors():
    out = handle_tool_call("recommend_optical_icon_size", {"font_px": 16})
    assert out["recommended_icon_px"] >= 16

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    with pytest.raises(ValueError, match="must be positive"):
        check_svg_scaling_ratio(0, 24, 16, 16)


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID

    assert main([
        "--tool",
        "check_svg_scaling_ratio",
        "--args",
        json.dumps({"viewbox_w": 24, "viewbox_h": 24, "render_w": 18, "render_h": 18}),
    ]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["passed"] is True
