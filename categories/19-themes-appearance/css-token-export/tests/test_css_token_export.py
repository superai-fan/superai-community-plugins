"""Unit tests for superai-css-token-export."""

from __future__ import annotations

import json

import pytest

from src.css_token_export import (
    PLUGIN_ID,
    convert_color_literal,
    export_theme_targets,
    get_sample_theme,
    handle_tool_call,
    main,
    validate_theme_tokens,
)


def test_convert_color_literal_all_platforms() -> None:
    lit = convert_color_literal("#2563eb", alpha=0.5)
    assert lit["hex"] == "#2563eb"
    assert lit["css"] == "rgba(37, 99, 235, 0.50)"
    assert lit["android_xml"] == "#802563EB"
    assert lit["compose"] == "Color(0x802563EB)"
    assert "Color(.sRGB," in lit["swiftui"]


def test_validate_theme_tokens_good_and_bad() -> None:
    good = validate_theme_tokens()
    assert good["valid"] is True
    assert good["total_tokens"] == 16

    bad = validate_theme_tokens({"colors": {"x": "not-hex"}, "spacing": {"bad": -4}})
    assert bad["valid"] is False
    assert len(bad["errors"]) == 2


def test_export_all_targets() -> None:
    bundle = export_theme_targets(namespace="NovaUI")
    assert set(bundle["outputs"].keys()) == {"css", "swiftui", "android_xml", "compose"}
    assert "--nova-ui-color-brand-primary: #2563eb;" in bundle["outputs"]["css"]
    assert "public enum NovaUiColor" in bundle["outputs"]["swiftui"]
    assert '<color name="nova_ui_brand_primary">#FF2563EB</color>' in bundle["outputs"]["android_xml"]
    assert "val BrandPrimary = Color(0xFF2563EB)" in bundle["outputs"]["compose"]


def test_export_subset_targets() -> None:
    bundle = export_theme_targets(targets=["css", "android_xml"])
    assert list(bundle["outputs"].keys()) == ["css", "android_xml"]


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        convert_color_literal("#fff", alpha=1.5)
    with pytest.raises(ValueError):
        convert_color_literal("zzz")
    with pytest.raises(ValueError):
        export_theme_targets(targets=["flutter"])
    with pytest.raises(ValueError):
        validate_theme_tokens([])  # type: ignore[arg-type]


def test_get_sample_theme() -> None:
    tpl = get_sample_theme()["tokens"]
    assert "colors" in tpl and "spacing" in tpl and "typography" in tpl


def test_android_xml_dimensions() -> None:
    bundle = export_theme_targets(targets=["android_xml"])
    assert "16dp" in bundle["outputs"]["android_xml"]
    assert "24sp" in bundle["outputs"]["android_xml"]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("convert_color_literal", {"hex": "#10b981"})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("unknown", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
