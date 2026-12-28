"""Unit tests for superai-density-scale-kit."""

from __future__ import annotations

import json

import pytest

from src.density_scale_kit import (
    PLUGIN_ID,
    audit_touch_targets,
    build_density_profile,
    compare_density_modes,
    export_density_css,
    handle_tool_call,
    main,
)


def test_build_density_profiles_order_monotonically() -> None:
    compact = build_density_profile("compact")
    cozy = build_density_profile("cozy")
    spacious = build_density_profile("spacious")
    touch = build_density_profile("touch")
    assert compact["tokens_px"]["control-height-md"] < cozy["tokens_px"]["control-height-md"]
    assert cozy["tokens_px"]["control-height-md"] < spacious["tokens_px"]["control-height-md"]
    assert spacious["tokens_px"]["control-height-md"] <= touch["tokens_px"]["control-height-md"]
    assert compact["rows_per_720px_viewport"] > touch["rows_per_720px_viewport"]


def test_compact_small_control_meets_wcag_24px_floor() -> None:
    prof = build_density_profile("compact", scale_override=0.7)
    assert prof["tokens_px"]["control-height-sm"] >= 24


def test_compare_density_modes_matrix() -> None:
    comp = compare_density_modes(["compact", "cozy", "touch"])
    assert set(comp["matrix_px"]["control-height-md"].keys()) == {"compact", "cozy", "touch"}
    assert comp["rows_per_720px"]["compact"] > comp["rows_per_720px"]["touch"]


def test_audit_touch_targets_aa_vs_44() -> None:
    cozy_aa = audit_touch_targets("cozy", require_touch_44=False)
    assert cozy_aa["all_pass"] is True

    cozy_44 = audit_touch_targets("cozy", require_touch_44=True)
    assert cozy_44["all_pass"] is False

    touch_44 = audit_touch_targets("touch", require_touch_44=True)
    assert touch_44["failed_count"] == 1  # control-height-sm is 36px


def test_export_density_css_and_json() -> None:
    css = export_density_css(export_format="css", prefix="ds")
    assert '[data-density="compact"]' in css["output"]
    assert '[data-density="touch"]' in css["output"]
    assert "--ds-control-height-md:" in css["output"]

    js = export_density_css(export_format="json")
    parsed = json.loads(js["output"])
    assert set(parsed.keys()) == {"compact", "cozy", "spacious", "touch"}
    assert parsed["cozy"]["control-height-md"]["$type"] == "dimension"


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        build_density_profile("ultra_tiny")
    with pytest.raises(ValueError):
        build_density_profile("cozy", base_font_px=6.0)
    with pytest.raises(ValueError):
        build_density_profile("cozy", scale_override=3.0)
    with pytest.raises(ValueError):
        export_density_css(export_format="scss")


def test_tokens_rem_matches_px() -> None:
    prof = build_density_profile("cozy")
    assert prof["tokens_rem"]["control-height-md"] == pytest.approx(prof["tokens_px"]["control-height-md"] / 16.0, abs=1e-4)


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("build_density_profile", {"mode": "spacious"})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("missing", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
