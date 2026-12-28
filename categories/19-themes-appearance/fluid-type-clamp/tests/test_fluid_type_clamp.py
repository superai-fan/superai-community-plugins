"""Unit tests for superai-fluid-type-clamp."""

from __future__ import annotations

import json

import pytest

from src.fluid_type_clamp import (
    PLUGIN_ID,
    build_fluid_scale,
    check_zoom_compliance,
    compute_clamp,
    export_fluid_css,
    handle_tool_call,
    main,
)


def test_compute_clamp_exact_midpoint() -> None:
    res = compute_clamp(min_px=16.0, max_px=32.0, min_vw=400.0, max_vw=1200.0, root_px=16.0)
    assert res["css"].startswith("clamp(1rem, ")
    assert res["css"].endswith(", 2rem)")
    assert res["midpoint_px"] == pytest.approx(24.0, abs=0.05)
    assert res["slope_vw"] == pytest.approx(2.0, abs=1e-4)
    assert res["zoom_check"]["wcag_200pct_zoom_safe"] is True


def test_compute_clamp_negative_intercept_formatting() -> None:
    res = compute_clamp(min_px=18.0, max_px=48.0, min_vw=360.0, max_vw=1280.0)
    assert "vw - " in res["css"] or "+" in res["css"]
    assert res["zoom_check"]["wcag_200pct_zoom_safe"] is False


def test_compute_clamp_equal_sizes_collapses() -> None:
    res = compute_clamp(min_px=16.0, max_px=16.0, min_vw=360.0, max_vw=1280.0)
    assert res["css"] == "1rem"


def test_check_zoom_compliance_threshold() -> None:
    safe = check_zoom_compliance(16.0, 40.0)
    assert safe["wcag_200pct_zoom_safe"] is True
    unsafe = check_zoom_compliance(16.0, 48.0)
    assert unsafe["wcag_200pct_zoom_safe"] is False
    assert "raise min_px" in unsafe["advice"]


def test_build_fluid_scale_monotonic_sizes() -> None:
    scale = build_fluid_scale(min_base_px=15.0, max_base_px=17.0, min_ratio=1.2, max_ratio=1.333)
    assert len(scale["steps"]) == 8
    mins = [s["min_px"] for s in scale["steps"]]
    maxs = [s["max_px"] for s in scale["steps"]]
    assert mins == sorted(mins)
    assert maxs == sorted(maxs)


def test_export_fluid_css() -> None:
    out = export_fluid_css(prefix="typo")
    css = out["css"]
    assert "--typo-text-base: clamp(" in css
    assert "--typo-lh-3xl:" in css
    assert "h1 {" in css


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        compute_clamp(16.0, 24.0, min_vw=1000.0, max_vw=800.0)
    with pytest.raises(ValueError):
        compute_clamp(0.0, 24.0)
    with pytest.raises(ValueError):
        build_fluid_scale(min_ratio=2.5)


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("compute_clamp", {"min_px": 14, "max_px": 20})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("unknown", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
