"""Unit tests for css-font-metric."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    calc_font_overrides,
    estimate_cls_risk,
    generate_font_stack_css,
    handle_tool_call,
    list_fallback_profiles,
    main,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-css-font-metric"
    assert {t["name"] for t in TOOL_SPEC} == {
        "calc_font_overrides",
        "list_fallback_profiles",
        "estimate_cls_risk",
        "generate_font_stack_css",
    }


def test_list_fallback_profiles_with_category_filter() -> None:
    all_prof = list_fallback_profiles()
    assert all_prof["count"] >= 8
    mono = list_fallback_profiles(category="monospace")
    assert mono["count"] == 1
    assert mono["profiles"][0]["name"] == "Courier New"


def test_calc_font_overrides_inter_to_arial() -> None:
    res = calc_font_overrides("Inter", "Arial")
    assert res["alias_family"] == "Inter Fallback"
    assert 105.0 <= res["overrides"]["size_adjust"] <= 109.0
    assert "size-adjust:" in res["font_face_css"]
    assert "ascent-override:" in res["font_face_css"]
    assert "descent-override:" in res["font_face_css"]
    assert "line-gap-override:" in res["font_face_css"]


def test_calc_font_overrides_custom_metrics() -> None:
    res = calc_font_overrides(
        target_name="BrandSans",
        fallback_name="LocalSans",
        target_metrics={"units_per_em": 1000, "ascent": 950, "descent": -250, "line_gap": 0, "avg_width": 500},
        fallback_metrics={"units_per_em": 1000, "ascent": 800, "descent": -200, "line_gap": 0, "avg_width": 400},
    )
    assert res["overrides"]["size_adjust"] == 125.0
    assert res["overrides"]["ascent_override"] == 76.0
    assert res["overrides"]["descent_override"] == 20.0
    assert res["overrides"]["line_gap_override"] == 0.0


def test_estimate_cls_risk_shows_reduction() -> None:
    serif_risk = estimate_cls_risk("Inter", "Times New Roman")
    assert serif_risk["before"]["risk_level"] == "medium"
    assert serif_risk["after"]["risk_level"] == "low"
    assert serif_risk["after"]["width_delta_pct"] < 0.2
    assert serif_risk["reduction_pct"] > 95.0
    mono_risk = estimate_cls_risk("Inter", "Courier New")
    assert mono_risk["before"]["risk_level"] == "high"
    assert mono_risk["after"]["risk_level"] == "low"


def test_generate_font_stack_css_multi_fallback() -> None:
    stack = generate_font_stack_css("Inter", fallbacks=["Arial", "Helvetica"], css_var="--font-display")
    assert stack["fallback_count"] == 2
    assert stack["css"].count("@font-face") == 2
    assert "--font-display:" in stack["css"]
    assert '"Inter Fallback 1"' in stack["stack_value"]


def test_handle_tool_call_and_cli_roundtrip(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("calc_font_overrides", {"target_name": "Roboto", "fallback_name": "Arial"})
    assert res["target_name"] == "Roboto"
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "estimate_cls_risk", "--args", '{"target_name": "Inter", "fallback_name": "Arial"}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["after"]["risk_level"] == "low"


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        calc_font_overrides("NoSuchFont", "Arial")
    with pytest.raises(ValueError):
        calc_font_overrides("", "Arial")
    with pytest.raises(ValueError):
        calc_font_overrides(
            "A",
            "B",
            target_metrics={"units_per_em": 0, "ascent": 900, "descent": -200},
            fallback_metrics={"units_per_em": 1000, "ascent": 900, "descent": -200},
        )
    with pytest.raises(ValueError):
        generate_font_stack_css("Inter", fallbacks=[], css_var="--font-sans")
    with pytest.raises(ValueError):
        generate_font_stack_css("Inter", fallbacks=["Arial"], css_var="bad-var")
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})
