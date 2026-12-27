"""Unit tests for superai-brand-logo-grid."""

from __future__ import annotations

import json

import pytest

from src.brand_logo_grid import (
    PLUGIN_ID,
    audit_logo_svg,
    compute_clearspace_spec,
    handle_tool_call,
    main,
    make_monochrome_variant,
    render_clearspace_svg,
)

GOOD_LOGO = (
    '<svg viewBox="0 0 120 40" xmlns="http://www.w3.org/2000/svg">'
    "<title>Acme Logo</title>"
    '<rect x="4" y="4" width="32" height="32" fill="#2563eb"/>'
    '<circle cx="60" cy="20" r="12" fill="#0ea5e9"/>'
    "</svg>"
)


def test_compute_clearspace_spec_orientations() -> None:
    horiz = compute_clearspace_spec(160, 40, unit_ratio=0.5)
    assert horiz["orientation"] == "horizontal"
    assert horiz["clearspace_unit"] == 20.0
    assert horiz["exclusion_box"] == {"width": 200.0, "height": 80.0}

    sq = compute_clearspace_spec(40, 40)
    assert sq["orientation"] == "square"
    assert sq["recommended_min_px"]["height"] == 20


def test_audit_logo_svg_good_scores_100() -> None:
    res = audit_logo_svg(GOOD_LOGO, clearspace_ratio=0.5)
    assert res["score"] == 100
    assert res["passed"] is True
    assert res["distinct_color_count"] == 2
    assert res["clearspace"]["orientation"] == "horizontal"


def test_audit_logo_svg_flags_issues() -> None:
    bad = '<svg><script>x()</script><text fill="#111">Hi</text></svg>'
    res = audit_logo_svg(bad)
    codes = {f["code"] for f in res["findings"]}
    assert "missing_viewbox" in codes
    assert "unsafe_tag" in codes
    assert "live_text_node" in codes
    assert "missing_a11y_title" in codes
    assert res["passed"] is False


def test_make_monochrome_variant() -> None:
    mono = make_monochrome_variant(GOOD_LOGO, ink="#ffffff")
    assert mono["attributes_updated"] == 2
    assert "#2563eb" not in mono["svg"]
    assert 'fill="#ffffff"' in mono["svg"]


def test_render_clearspace_svg() -> None:
    out = render_clearspace_svg(120, 40, unit_ratio=0.5, label="ACME <X>")
    assert "&lt;X&gt;" in out["svg"]
    assert "Clearspace: 20px" in out["svg"]


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        compute_clearspace_spec(0, 40)
    with pytest.raises(ValueError):
        compute_clearspace_spec(40, 40, unit_ratio=5.0)
    with pytest.raises(ValueError):
        audit_logo_svg('<!DOCTYPE svg><svg viewBox="0 0 10 10"/>')
    with pytest.raises(ValueError):
        make_monochrome_variant(GOOD_LOGO, ink="  ")


def test_vertical_orientation_min_height() -> None:
    vert = compute_clearspace_spec(40, 120)
    assert vert["orientation"] == "vertical"
    assert vert["recommended_min_px"]["height"] == 36


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("compute_clearspace_spec", {"width": 100, "height": 50})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("unknown", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
