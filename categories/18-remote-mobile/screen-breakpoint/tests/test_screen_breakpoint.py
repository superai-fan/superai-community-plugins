"""Unit tests for screen-breakpoint."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    classify_viewport_breakpoint,
    compute_dpr_asset_matrix,
    generate_css_media_queries,
    handle_tool_call,
    list_device_viewports,
)
from src.screen_breakpoint import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-screen-breakpoint"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "list_device_viewports",
        "classify_viewport_breakpoint",
        "compute_dpr_asset_matrix",
        "generate_css_media_queries",
    }


def test_list_device_viewports_filters() -> None:
    all_devs = list_device_viewports()
    assert all_devs["count"] >= 8

    phones = list_device_viewports(category="phone", min_width=390)
    assert phones["count"] >= 2
    assert all(d["category"] == "phone" and d["width"] >= 390 for d in phones["devices"])
    assert phones["devices"][0]["usable_height"] < phones["devices"][0]["height"]


def test_list_device_viewports_invalid_category() -> None:
    with pytest.raises(ValueError, match="Unsupported category"):
        list_device_viewports(category="smartwatch")


def test_classify_viewport_breakpoint_portrait_and_landscape() -> None:
    p = classify_viewport_breakpoint(390, 844, dpr=3.0, insets={"top": 47, "bottom": 34})
    assert p["breakpoint"] == "xs"
    assert p["orientation"] == "portrait"
    assert p["usable_height"] == 763
    assert p["physical_resolution"] == "1170x2532"
    assert p["recommended_touch_target_px"] == 44

    tab = classify_viewport_breakpoint(1024, 768, dpr=2.0)
    assert tab["breakpoint"] == "lg"
    assert tab["orientation"] == "landscape"


def test_compute_dpr_asset_matrix_sizes_and_rgba() -> None:
    mat = compute_dpr_asset_matrix(100, 50, scales=[1, 2, 3])
    assert mat["variant_count"] == 3
    v3 = mat["variants"][2]
    assert v3["suffix"] == "@3x"
    assert v3["dimensions"] == "300x150"
    assert v3["decoded_rgba_bytes"] == 300 * 150 * 4


def test_compute_dpr_asset_matrix_validation() -> None:
    with pytest.raises(ValueError, match="positive integer"):
        compute_dpr_asset_matrix(0, 50)


def test_generate_css_media_queries_safe_area_and_dpr() -> None:
    out = generate_css_media_queries(include_safe_area=True, include_dpr_rules=True)
    css = out["css"]
    assert "@media (min-width: 768px)" in css
    assert "env(safe-area-inset-top" in css
    assert "min-resolution: 2dppx" in css


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("classify_viewport_breakpoint", {"width": 430, "height": 932})
    assert res["breakpoint"] == "xs"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
