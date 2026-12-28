"""Unit tests for superai-oklch-palette-forge."""

from __future__ import annotations

import json

import pytest

from src.oklch_palette_forge import (
    PLUGIN_ID,
    SCALE_STEPS,
    audit_contrast,
    contrast_ratio,
    convert_color,
    export_tokens,
    gamut_map_oklch,
    generate_harmony,
    generate_scale,
    handle_tool_call,
    hex_to_oklch,
    main,
    oklch_to_hex,
    parse_hex,
    relative_luminance,
)


def test_parse_hex_short_and_long() -> None:
    assert parse_hex("#fff") == (1.0, 1.0, 1.0)
    assert parse_hex("000000") == (0.0, 0.0, 0.0)
    r, g, b = parse_hex("#3b82f6")
    assert round(r * 255) == 59
    assert round(g * 255) == 130
    assert round(b * 255) == 246


def test_parse_hex_invalid() -> None:
    with pytest.raises(ValueError):
        parse_hex("#12345")
    with pytest.raises(ValueError):
        parse_hex("#zzzzzz")


def test_roundtrip_hex_oklch_hex() -> None:
    for sample in ("#000000", "#ffffff", "#3b82f6", "#10b981", "#ef4444", "#f59e0b"):
        lch = hex_to_oklch(sample)
        assert oklch_to_hex(lch) == sample


def test_gamut_map_reduces_out_of_gamut_chroma() -> None:
    mapped, clipped = gamut_map_oklch((0.7, 0.55, 145.0))
    assert clipped is True
    assert 0.0 < mapped[1] < 0.55
    assert oklch_to_hex(mapped).startswith("#")


def test_relative_luminance_and_contrast_extremes() -> None:
    assert relative_luminance("#000000") == pytest.approx(0.0, abs=1e-6)
    assert relative_luminance("#ffffff") == pytest.approx(1.0, abs=1e-6)
    assert contrast_ratio("#000000", "#ffffff") == pytest.approx(21.0, abs=1e-3)
    assert contrast_ratio("#3b82f6", "#3b82f6") == pytest.approx(1.0, abs=1e-6)


def test_generate_scale_has_11_monotonic_lightness_steps() -> None:
    result = generate_scale(seed="#3b82f6", name="Ocean Blue", hue_drift=8.0, harmony="triadic")
    assert result["name"] == "ocean-blue"
    assert len(result["steps"]) == 11
    lightness = [result["steps"][str(step)]["oklch"][0] for step in SCALE_STEPS]
    assert lightness == sorted(lightness, reverse=True)
    assert set(result["harmony"]["seeds"].keys()) == {"base", "accent_1", "accent_2"}


def test_generate_harmony_invalid_scheme() -> None:
    with pytest.raises(ValueError):
        generate_harmony("#3b82f6", scheme="pentagram")


def test_audit_contrast_pair_and_scale_matrix() -> None:
    pair = audit_contrast(foreground="#0f172a", background="#f8fafc", min_ratio=4.5)
    assert pair["mode"] == "pair"
    assert pair["passes_aaa_normal"] is True
    assert pair["grade"] == "AAA"

    matrix = audit_contrast(seed="#6366f1", min_ratio=4.5)
    assert matrix["mode"] == "scale_matrix"
    assert matrix["passing_count"] > 0
    assert matrix["aaa_count"] > 0
    assert matrix["recommended_light_surface_text"]["ratio"] >= 7.0


def test_export_tokens_css_json_tailwind() -> None:
    css = export_tokens({"brand": "#2563eb"}, export_format="css", color_format="oklch", include_dark=True, prefix="ui")
    assert "--ui-brand-50: oklch(" in css["output"]
    assert '[data-theme="dark"]' in css["output"]
    assert css["token_count"] == 11

    dtcg = export_tokens({"brand": "#2563eb"}, export_format="json", color_format="hex")
    parsed = json.loads(dtcg["output"])
    assert parsed["brand"]["500"]["$type"] == "color"
    assert parsed["brand"]["500"]["$value"].startswith("#")

    tw = export_tokens({"brand": "#2563eb"}, export_format="tailwind", color_format="hex")
    assert tw["output"].startswith("module.exports = ")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok_res = handle_tool_call("convert_color", {"oklch": [0.65, 0.15, 250.0]})
    assert ok_res["ok"] is True
    assert ok_res["plugin"] == PLUGIN_ID
    assert ok_res["result"]["css_oklch"].startswith("oklch(")

    err_res = handle_tool_call("unknown_tool", {})
    assert err_res["ok"] is False

    bad_args = handle_tool_call("convert_color", {"hex": "#3b82f6", "oklch": [0.5, 0.1, 10]})
    assert bad_args["ok"] is False

    code = main(["--list-tools"])
    assert code == 0
    captured = capsys.readouterr()
    spec = json.loads(captured.out)
    assert spec["plugin_id"] == PLUGIN_ID
    assert len(spec["tools"]) == 4

    assert convert_color(hex_color="#10b981")["best_ink"]["ink"] in ("#0b0d10", "#ffffff")
