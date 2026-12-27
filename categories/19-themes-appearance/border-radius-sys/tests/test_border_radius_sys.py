"""Unit tests for superai-border-radius-sys."""

from __future__ import annotations

import json

import pytest

from src.border_radius_sys import (
    PLUGIN_ID,
    audit_nesting_pair,
    compute_nested_radii,
    generate_radius_scale,
    handle_tool_call,
    main,
    render_concentric_svg,
)


def test_compute_nested_radii_multi_layer() -> None:
    res = compute_nested_radii(24.0, [8.0, 6.0, 12.0])
    assert res["layer_count"] == 4
    assert [layer["radius_px"] for layer in res["layers"]] == [24.0, 16.0, 10.0, 0.0]
    assert res["layers"][-1]["clamped_to_zero"] is True
    assert res["css_formula"] == "max(0px, 24px - 26px)"


def test_generate_radius_scale_outputs_css_formula() -> None:
    scale = generate_radius_scale(preset="balanced", prefix="r")
    assert scale["tokens_px"]["lg"] == 12
    assert "--r-xl: 16px;" in scale["css"]
    assert "max(0px, calc(var(--card-r) - var(--card-p)))" in scale["css"]


def test_audit_nesting_pair_statuses() -> None:
    good = audit_nesting_pair(20.0, 8.0, 12.0)
    assert good["status"] == "concentric"
    assert good["passes"] is True

    too_round = audit_nesting_pair(20.0, 8.0, 18.0)
    assert too_round["status"] == "too_round"
    assert too_round["delta_px"] == 6.0

    too_sharp = audit_nesting_pair(20.0, 8.0, 4.0)
    assert too_sharp["status"] == "too_sharp"
    assert too_sharp["delta_px"] == -8.0


def test_render_concentric_svg_valid_markup() -> None:
    out = render_concentric_svg(24.0, [10.0, 8.0], width=300, height=180)
    assert out["layer_count"] == 3
    assert out["svg"].startswith("<svg ")
    assert 'rx="24"' in out["svg"]
    assert 'rx="14"' in out["svg"]
    assert 'rx="6"' in out["svg"]


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        compute_nested_radii(-5.0, [4.0])
    with pytest.raises(ValueError):
        compute_nested_radii(12.0, [])
    with pytest.raises(ValueError):
        generate_radius_scale("rounded_max")
    with pytest.raises(ValueError):
        audit_nesting_pair(10.0, -2.0, 8.0)
    with pytest.raises(ValueError):
        render_concentric_svg(12.0, [4.0], width=40)


def test_audit_clamps_ideal_at_zero() -> None:
    res = audit_nesting_pair(8.0, 12.0, 0.0)
    assert res["ideal_inner_radius_px"] == 0.0
    assert res["passes"] is True


def test_sharp_preset_values() -> None:
    sharp = generate_radius_scale("sharp")
    assert sharp["tokens_px"]["xs"] == 0
    assert sharp["tokens_px"]["2xl"] == 6


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("compute_nested_radii", {"outer_radius_px": 16, "paddings_px": [4, 4]})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("unknown", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
