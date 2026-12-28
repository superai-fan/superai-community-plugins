"""Unit tests for mobile-grid-spec."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_safe_area_budget,
    build_breakpoint_matrix,
    compute_adaptive_grid,
    export_layout_tokens,
    handle_tool_call,
    main,
)


def test_compute_adaptive_grid_phone_portrait() -> None:
    res = compute_adaptive_grid(width_pt=390, height_pt=844)
    assert res["plugin_id"] == PLUGIN_ID
    assert res["device_family"] == "phone"
    assert res["size_class"] == "phone"
    assert res["columns"] == 4
    assert res["margin_pt"] == 16.0
    assert res["gutter_pt"] == 12.0
    assert res["column_width_pt"] == 80.5
    assert res["warnings"] == []


def test_compute_adaptive_grid_foldable_dual_pane() -> None:
    res = compute_adaptive_grid(width_pt=840, height_pt=900, fold_hinge_pt=20, preferred_columns=8)
    assert res["device_family"] == "foldable"
    assert res["foldable_split"]["enabled"] is True
    assert res["foldable_split"]["columns_per_pane"] == 4
    assert res["foldable_split"]["left_pane_width_pt"] == 410.0


def test_compute_adaptive_grid_narrow_column_warning() -> None:
    res = compute_adaptive_grid(width_pt=360, height_pt=720, preferred_columns=8, min_column_pt=50)
    assert len(res["warnings"]) >= 1
    assert "below min_column_pt" in res["warnings"][0]


def test_audit_safe_area_budget_normal_and_keyboard() -> None:
    ok = audit_safe_area_budget(390, 844, safe_insets={"top": 59, "bottom": 34})
    assert ok["status"] == "pass"
    assert ok["usable_box"]["height_pt"] == 658.0

    kb = audit_safe_area_budget(
        390,
        844,
        safe_insets={"top": 59, "bottom": 34},
        chrome_bars={"nav_bar_pt": 44, "tab_bar_pt": 49, "keyboard_pt": 336},
    )
    codes = {f["code"] for f in kb["findings"]}
    assert "SIA-004" in codes
    assert "SIA-005" in codes


def test_audit_safe_area_budget_overflow_and_asymmetry() -> None:
    res = audit_safe_area_budget(
        320,
        400,
        safe_insets={"top": 120, "bottom": 120, "left": 44, "right": 0},
        chrome_bars={"nav_bar_pt": 100, "tab_bar_pt": 100},
    )
    assert res["status"] == "fail"
    codes = {f["code"] for f in res["findings"]}
    assert "SIA-001" in codes
    assert "SIA-006" in codes


def test_export_layout_tokens_css_and_json() -> None:
    res = export_layout_tokens(
        390,
        844,
        safe_insets={"top": 59, "bottom": 34},
        prefix="App_1",
        density_scale=1.0,
    )
    assert res["prefix"] == "app_1"
    assert "env(safe-area-inset-top, 0px)" in res["css"]
    assert "--app_1-grid-columns: 4;" in res["css"]
    assert res["tokens"]["ios"]["minTapTargetPt"] == 44.0
    assert res["tokens"]["android"]["minTouchTargetDp"] == 48.0


def test_build_breakpoint_matrix_defaults() -> None:
    res = build_breakpoint_matrix()
    assert res["count"] == 6
    assert "| Preset | Viewport (pt) |" in res["markdown_table"]
    names = [r["name"] for r in res["rows"]]
    assert "modern-phone" in names
    assert "foldable-open" in names


def test_error_handling_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    with pytest.raises(ValueError):
        compute_adaptive_grid(width_pt=0, height_pt=800)
    with pytest.raises(ValueError):
        handle_tool_call("missing_tool", {})

    dispatched = handle_tool_call("compute_adaptive_grid", {"width_pt": 768, "height_pt": 1024})
    assert dispatched["columns"] == 8

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
