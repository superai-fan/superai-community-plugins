"""Unit tests for superai-wcag-palette-mat."""

from __future__ import annotations

import json

import pytest

from src.wcag_palette_mat import (
    PLUGIN_ID,
    apca_lc,
    build_contrast_matrix,
    compute_pair_contrast,
    handle_tool_call,
    main,
    render_matrix_markdown,
    render_swatch_html,
    wcag_ratio,
)


def test_wcag_and_apca_extremes() -> None:
    assert wcag_ratio("#000000", "#ffffff") == pytest.approx(21.0, abs=1e-3)
    assert wcag_ratio("#123456", "#123456") == pytest.approx(1.0, abs=1e-6)
    assert apca_lc("#000000", "#ffffff") > 100.0
    assert apca_lc("#ffffff", "#000000") < -100.0
    assert apca_lc("#333333", "#333333") == 0.0


def test_compute_pair_contrast_polarities() -> None:
    dark_on_light = compute_pair_contrast("#0f172a", "#f8fafc")
    assert dark_on_light["wcag_grade"] == "AAA"
    assert dark_on_light["apca_polarity"] == "dark_on_light"
    assert dark_on_light["apca_usage"] == "body_preferred"

    light_on_dark = compute_pair_contrast("#f8fafc", "#0f172a")
    assert light_on_dark["apca_polarity"] == "light_on_dark"


def test_build_contrast_matrix_counts() -> None:
    pal = {"white": "#ffffff", "ink": "#0f172a", "brand": "#2563eb"}
    mat = build_contrast_matrix(pal, min_ratio=4.5)
    assert mat["summary"]["color_count"] == 3
    assert mat["summary"]["ordered_pairs"] == 6
    assert mat["summary"]["wcag_aa_pairs"] >= 4
    assert len(mat["matrix"]) == 3
    assert len(mat["matrix"][0]) == 3


def test_render_swatch_html_zero_cdn_and_escaped() -> None:
    pal = {"paper": "#ffffff", "ink": "#111827"}
    out = render_swatch_html(pal, title="Brand <Matrix>")
    doc = out["html"]
    assert "&lt;Matrix&gt;" in doc
    assert "cdn." not in doc
    assert "<script" not in doc.lower()
    assert 'class="badge"' in doc


def test_render_matrix_markdown() -> None:
    md = render_matrix_markdown({"paper": "#ffffff", "ink": "#0f172a"})
    assert "# Contrast Matrix Report" in md["markdown"]
    assert "(AAA)" in md["markdown"]


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        build_contrast_matrix({"only_one": "#000000"})
    with pytest.raises(ValueError):
        build_contrast_matrix({"a": "#000", "b": "#fff"}, min_ratio=25.0)
    with pytest.raises(ValueError):
        compute_pair_contrast("not-hex", "#ffffff")


def test_default_palette_matrix_passes_thresholds() -> None:
    mat = build_contrast_matrix()
    assert mat["summary"]["color_count"] == 9
    assert mat["summary"]["wcag_aaa_pairs"] > 0
    assert mat["summary"]["apca_headline_pairs"] > 0


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("compute_pair_contrast", {"foreground": "#0f172a", "background": "#ffffff"})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("missing", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
