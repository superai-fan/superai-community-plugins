"""Unit tests for superai-svg-pattern-forge."""

from __future__ import annotations

import json

import pytest

from src.svg_pattern_forge import (
    PATTERN_TYPES,
    PLUGIN_ID,
    audit_pattern_contrast,
    generate_pattern,
    handle_tool_call,
    list_pattern_types,
    main,
    render_preview_html,
)


def test_generate_all_pattern_types() -> None:
    for kind in PATTERN_TYPES:
        res = generate_pattern(kind, size=24, stroke_width=1.2, opacity=0.14)
        assert res["pattern"] == kind
        assert res["svg"].startswith("<svg ")
        assert res["data_uri"].startswith("data:image/svg+xml,")
        assert "background-image: url(" in res["css"]


def test_generate_isometric_aspect_and_rotation() -> None:
    res = generate_pattern("isometric", size=40, rotation_deg=30.0)
    assert res["tile_px"]["width"] == 40
    assert res["tile_px"]["height"] == 35
    assert 'transform="rotate(30 ' in res["svg"]


def test_audit_pattern_contrast_bands() -> None:
    subtle = audit_pattern_contrast("#334155", "#f8fafc", opacity=0.08)
    assert subtle["subtlety_band"] == "subtle"
    assert subtle["effective_contrast_ratio"] < 1.25

    bold = audit_pattern_contrast("#000000", "#ffffff", opacity=0.9)
    assert bold["subtlety_band"] == "bold"
    assert bold["effective_contrast_ratio"] > 5.0


def test_data_uri_escapes_hash_and_brackets() -> None:
    res = generate_pattern("dots", foreground="#123456", background="#ffffff")
    assert "#" not in res["data_uri"]
    assert "<" not in res["data_uri"]
    assert ">" not in res["data_uri"]
    assert "%23123456" in res["data_uri"]


def test_render_preview_html_escapes_title_and_zero_cdn() -> None:
    out = render_preview_html("chevron", title='Grid <Demo> "1"')
    html_doc = out["html"]
    assert "&lt;Demo&gt;" in html_doc
    assert "cdn." not in html_doc
    assert "<script" not in html_doc.lower()


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        generate_pattern("hexagon_warp")
    with pytest.raises(ValueError):
        generate_pattern("dots", size=4)
    with pytest.raises(ValueError):
        generate_pattern("dots", stroke_width=20.0)
    with pytest.raises(ValueError):
        audit_pattern_contrast("#000", "#fff", opacity=0.0)


def test_list_pattern_types_metadata() -> None:
    meta = list_pattern_types()
    assert len(meta["patterns"]) == 8
    assert "waves" in meta["patterns"]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("generate_pattern", {"pattern": "diamonds", "size": 32})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("missing", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
