"""Unit tests for superai-brand-kit-export."""

from __future__ import annotations

import json

import pytest

from src.brand_kit_export import (
    DEFAULT_BRAND_SPEC,
    PLUGIN_ID,
    export_brand_bundle,
    get_default_brand_spec,
    handle_tool_call,
    main,
    render_styleguide_html,
    validate_brand_spec,
)


def test_validate_default_brand_spec() -> None:
    res = validate_brand_spec()
    assert res["valid"] is True
    assert res["warnings"] == []
    assert res["contrast_checks"]["text_on_background"] >= 10.0


def test_validate_flags_missing_section_and_low_contrast() -> None:
    bad = {
        "name": "Bad",
        "colors": {"text": "#cbd5e1", "background": "#ffffff", "broken": "nope"},
    }
    res = validate_brand_spec(bad)
    assert res["valid"] is False
    assert any("typography" in e for e in res["errors"])
    assert any("broken" in e for e in res["errors"])
    assert len(res["warnings"]) == 1


def test_export_brand_bundle_all_formats() -> None:
    bundle = export_brand_bundle(DEFAULT_BRAND_SPEC, prefix="acme")
    assert set(bundle["outputs"].keys()) == {"css", "scss", "json", "html"}
    assert "--acme-colors-primary: #2563eb;" in bundle["outputs"]["css"]
    assert "$acme-radii-md: 8px;" in bundle["outputs"]["scss"]
    dtcg = json.loads(bundle["outputs"]["json"])
    assert dtcg["colors"]["primary"]["$type"] == "color"
    assert "<!doctype html>" in bundle["outputs"]["html"]


def test_render_styleguide_html_zero_cdn_and_escaped() -> None:
    custom = dict(DEFAULT_BRAND_SPEC, name="Brand <One>")
    out = render_styleguide_html(custom, prefix="ui")
    doc = out["html"]
    assert "&lt;One&gt;" in doc
    assert "cdn." not in doc
    assert "<script" not in doc.lower()


def test_invalid_format_raises_value_error() -> None:
    with pytest.raises(ValueError):
        export_brand_bundle(formats=["less"])
    with pytest.raises(ValueError):
        validate_brand_spec([])  # type: ignore[arg-type]


def test_get_default_brand_spec_template() -> None:
    tpl = get_default_brand_spec()["spec"]
    assert "colors" in tpl and "elevation" in tpl


def test_export_subset_formats() -> None:
    bundle = export_brand_bundle(formats=["css", "scss"])
    assert bundle["formats"] == ["css", "scss"]
    assert "json" not in bundle["outputs"]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("export_brand_bundle", {"prefix": "ui", "formats": ["css", "json"]})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("unknown", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
