"""Unit tests for superai-type-rhythm-grid."""

from __future__ import annotations

import json

import pytest

from src.type_rhythm_grid import (
    PLUGIN_ID,
    audit_rhythm_alignment,
    build_rhythm_scale,
    export_rhythm_css,
    handle_tool_call,
    main,
    snap_to_baseline,
)


def test_snap_to_baseline_4px_and_8px() -> None:
    s4 = snap_to_baseline(16.0, baseline_px=4, min_leading_ratio=1.5, margin_bottom_px=10.0)
    assert s4["line_height_px"] == 24
    assert s4["margin_bottom_px"] == 8
    assert s4["aligned"] is True

    s8 = snap_to_baseline(15.0, baseline_px=8, min_leading_ratio=1.4, margin_top_px=13.0)
    assert s8["line_height_px"] % 8 == 0
    assert s8["margin_top_px"] % 8 == 0
    assert s8["aligned"] is True


def test_build_rhythm_scale_all_aligned() -> None:
    for unit in (4, 8):
        scale = build_rhythm_scale(baseline_px=unit, body_px=16.0)
        assert scale["all_aligned"] is True
        assert scale["role_count"] == 8
        for info in scale["roles"].values():
            assert info["line_height_px"] % unit == 0


def test_audit_rhythm_alignment_flags_drift() -> None:
    res = audit_rhythm_alignment([
        {"name": "p", "line_height_px": 24, "margin_bottom_px": 16},
        {"name": "h2", "line_height_px": 31, "margin_top_px": 22},
    ], baseline_px=4)
    assert res["all_aligned"] is False
    assert res["misaligned_count"] == 1
    bad = res["elements"][1]
    assert bad["suggested_line_height_px"] == 32
    assert "line_height_px" in bad["drifts_px"]
    assert "margin_top_px" in bad["drifts_px"]


def test_export_rhythm_css_with_debug_grid() -> None:
    out = export_rhythm_css(baseline_px=8, body_px=16.0, prefix="vr", include_debug_grid=True)
    css = out["css"]
    assert "--vr-unit: 8px;" in css
    assert ".prose h1 {" in css
    assert ".baseline-debug {" in css
    assert "background-size: 100% 8px;" in css


def test_export_rhythm_css_without_debug_grid() -> None:
    out = export_rhythm_css(baseline_px=4, include_debug_grid=False)
    assert ".baseline-debug" not in out["css"]


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        snap_to_baseline(16.0, baseline_px=6)
    with pytest.raises(ValueError):
        snap_to_baseline(2.0)
    with pytest.raises(ValueError):
        build_rhythm_scale(baseline_px=10)
    with pytest.raises(ValueError):
        audit_rhythm_alignment([])


def test_audit_clean_elements_pass() -> None:
    res = audit_rhythm_alignment([{"name": "body", "line_height_px": 24, "margin_bottom_px": 16}], baseline_px=8)
    assert res["all_aligned"] is True


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("build_rhythm_scale", {"baseline_px": 4, "body_px": 16})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("unknown", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
