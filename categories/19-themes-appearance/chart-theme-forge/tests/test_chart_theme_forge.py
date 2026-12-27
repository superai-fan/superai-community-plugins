"""Unit tests for superai-chart-theme-forge."""

from __future__ import annotations

import json

import pytest

from src.chart_theme_forge import (
    CHART_STYLES,
    PLUGIN_ID,
    audit_chart_theme,
    export_chart_theme_css,
    generate_chart_theme,
    handle_tool_call,
    main,
    render_sample_chart_svg,
)


def test_all_chart_styles_pass_wcag_in_light_and_dark() -> None:
    for style in CHART_STYLES:
        for mode in ("light", "dark"):
            theme = generate_chart_theme(style=style, mode=mode)
            assert theme["audit"]["passes_all"] is True, f"{style}/{mode} failed: {theme['audit']['failures']}"
            assert len(theme["categorical"]) == 6
            assert len(theme["sequential"]) == 5


def test_audit_flags_low_contrast_series() -> None:
    theme = generate_chart_theme("executive", "light")
    theme["categorical"] = ["#eeeeee"]
    report = audit_chart_theme(theme)
    assert report["passes_all"] is False
    assert "series_0" in report["failures"]


def test_export_chart_theme_css_dual_modes() -> None:
    out = export_chart_theme_css(style="oceanic", prefix="viz")
    assert out["light_passes"] is True
    assert out["dark_passes"] is True
    assert "--viz-series-1:" in out["css"]
    assert '[data-theme="dark"]' in out["css"]


def test_render_sample_chart_svg_zero_cdn() -> None:
    out = render_sample_chart_svg(style="high_contrast", mode="dark", values=[10, 40, 25], title="Latency")
    svg = out["svg"]
    assert svg.startswith("<svg ")
    assert "Latency" in svg
    assert "<script" not in svg.lower()
    assert "cdn." not in svg


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        generate_chart_theme(style="neon")
    with pytest.raises(ValueError):
        generate_chart_theme(mode="sepia")
    with pytest.raises(ValueError):
        audit_chart_theme({})
    with pytest.raises(ValueError):
        render_sample_chart_svg(values=[-5, 10])


def test_tooltip_contrast_passes_aaa() -> None:
    for mode in ("light", "dark"):
        theme = generate_chart_theme("editorial", mode=mode)
        tt = next(c for c in theme["audit"]["checks"] if c["element"] == "tooltip_text")
        assert tt["ratio"] >= 7.0


def test_diverging_ramp_present() -> None:
    theme = generate_chart_theme("oceanic", "light")
    assert len(theme["diverging"]) == 5


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("generate_chart_theme", {"style": "executive", "mode": "light"})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("unknown", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
