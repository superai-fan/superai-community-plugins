"""Unit tests for superai-css-shadow-lab."""

from __future__ import annotations

import json

import pytest

from src.css_shadow_lab import (
    PLUGIN_ID,
    audit_shadow_css,
    build_layered_shadow,
    export_shadow_tokens,
    generate_elevation_scale,
    handle_tool_call,
    main,
)


def test_build_layered_shadow_geometry_and_drop_shadow() -> None:
    res = build_layered_shadow(layers=4, max_distance=20.0, max_blur=36.0, light_angle_deg=90.0, tint_hex="#1e293b")
    assert res["layers"] == 4
    assert len(res["layer_specs"]) == 4
    assert res["layer_specs"][0]["blur"] < res["layer_specs"][-1]["blur"]
    assert res["filter_drop_shadow"].startswith("drop-shadow(")
    assert "rgba(30, 41, 59," in res["box_shadow"]


def test_build_layered_shadow_dark_rim() -> None:
    res = build_layered_shadow(layers=3, dark_rim=True)
    assert res["box_shadow"].startswith("inset 0 1px 0 rgba(255, 255, 255, 0.07)")


def test_generate_elevation_scale_light_and_dark() -> None:
    light = generate_elevation_scale(theme="light")
    dark = generate_elevation_scale(theme="dark")
    assert list(light["levels"].keys()) == ["e1", "e2", "e3", "e4", "e5", "e6"]
    assert "inset" not in light["levels"]["e2"]["box_shadow"]
    assert "inset" in dark["levels"]["e2"]["box_shadow"]


def test_export_shadow_tokens_css_and_json() -> None:
    css = export_shadow_tokens(export_format="css", prefix="elev", include_dark=True)
    assert "--elev-e1:" in css["output"]
    assert '[data-theme="dark"]' in css["output"]

    js = export_shadow_tokens(export_format="json", include_dark=False)
    parsed = json.loads(js["output"])
    assert "light" in parsed and "dark" not in parsed
    assert parsed["light"]["e3"]["$type"] == "shadow"


def test_audit_shadow_css_clean_vs_harsh() -> None:
    smooth = generate_elevation_scale("light")["levels"]["e3"]["box_shadow"]
    good = audit_shadow_css(smooth)
    assert good["score"] == 100
    assert good["layer_count"] == 4

    harsh = audit_shadow_css("0 4px 180px rgba(0, 0, 0, 0.6)")
    codes = {f["code"] for f in harsh["findings"]}
    assert "single_layer" in codes
    assert "muddy_alpha" in codes
    assert "extreme_blur" in codes
    assert harsh["score"] < 65


def test_audit_shadow_none() -> None:
    assert audit_shadow_css("none")["score"] == 100


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        build_layered_shadow(layers=1)
    with pytest.raises(ValueError):
        build_layered_shadow(total_alpha=0.99)
    with pytest.raises(ValueError):
        generate_elevation_scale(theme="sepia")
    with pytest.raises(ValueError):
        export_shadow_tokens(export_format="yaml")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("generate_elevation_scale", {"theme": "dark"})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("unknown", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
