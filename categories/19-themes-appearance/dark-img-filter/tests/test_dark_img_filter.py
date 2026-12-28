"""Unit tests for superai-dark-img-filter."""

from __future__ import annotations

import json

import pytest

from src.dark_img_filter import (
    PLUGIN_ID,
    audit_media_filter_css,
    export_media_stylesheet,
    get_media_filter,
    handle_tool_call,
    main,
    simulate_filter_swatch,
)


def test_get_media_filter_chart_and_photo() -> None:
    chart = get_media_filter("chart", intensity=1.0)
    assert "invert(" in chart["filter"]
    assert "hue-rotate(180deg)" in chart["filter"]

    photo = get_media_filter("photo", intensity=1.0, hover_restore=True)
    assert "invert(" not in photo["filter"]
    assert ":hover" in photo["css"]
    assert "filter: none;" in photo["css"]


def test_simulate_filter_swatch_invert_flips_white_to_dark() -> None:
    sim = simulate_filter_swatch("#ffffff", invert=0.92, hue_rotate_deg=180.0, brightness=0.96)
    assert sim["luma_before"] == pytest.approx(1.0, abs=0.01)
    assert sim["luma_after"] < 0.15
    assert sim["after"].startswith("#")


def test_simulate_filter_swatch_identity() -> None:
    sim = simulate_filter_swatch("#3b82f6")
    assert sim["before"] == sim["after"]
    assert sim["filter"] == "none"


def test_export_media_stylesheet_contains_all_profiles() -> None:
    out = export_media_stylesheet(include_media_query=True, hover_restore=True)
    assert out["profile_count"] == 7
    assert "@media (prefers-color-scheme: dark)" in out["css"]
    assert "dm-chart" in out["css"]
    assert "dm-logo-dark" in out["css"]


def test_audit_media_filter_css_detects_pitfalls() -> None:
    clean = export_media_stylesheet(include_media_query=False)["css"]
    good = audit_media_filter_css(clean)
    assert good["score"] == 100

    bad = "img { filter: invert(1); } .photo { filter: invert(0.9) brightness(0.3); } .chart { filter: invert(1); }"
    report = audit_media_filter_css(bad)
    codes = {f["code"] for f in report["findings"]}
    assert "blanket_img_invert" in codes
    assert "inverted_photo" in codes
    assert "chart_missing_hue_rotate" in codes
    assert "excessive_dimming" in codes


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        get_media_filter("hologram")
    with pytest.raises(ValueError):
        get_media_filter("photo", intensity=3.0)
    with pytest.raises(ValueError):
        simulate_filter_swatch("#fff", invert=2.0)
    with pytest.raises(ValueError):
        audit_media_filter_css("")


def test_intensity_scaling_softens_photo_dimming() -> None:
    mild = get_media_filter("photo", intensity=0.5)
    strong = get_media_filter("photo", intensity=1.2)
    assert mild["params"]["brightness"] > strong["params"]["brightness"]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("get_media_filter", {"media_type": "line_art"})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("unknown", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
