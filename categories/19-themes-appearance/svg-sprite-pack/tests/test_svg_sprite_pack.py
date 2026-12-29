"""Unit tests for superai-svg-sprite-pack."""

from __future__ import annotations

import json

import pytest

from src.svg_sprite_pack import (
    PLUGIN_ID,
    build_usage_snippets,
    compile_sprite,
    handle_tool_call,
    list_sprite_symbols,
    main,
    render_sprite_gallery,
)

ICONS = {
    "home": '<svg viewBox="0 0 24 24" fill="none" stroke="#111"><path d="M3 10l9-7 9 7"/></svg>',
    "badge": (
        '<svg width="20" height="20"><defs>'
        '<linearGradient id="g1"><stop offset="0%" stop-color="#fff"/></linearGradient>'
        '</defs><rect width="20" height="20" fill="url(#g1)"/></svg>'
    ),
}


def test_compile_sprite_merges_and_prefixes_ids() -> None:
    res = compile_sprite(ICONS, prefix="ui-", convert_current_color=True)
    assert res["symbol_count"] == 2
    svg = res["sprite_svg"]
    assert '<symbol id="ui-home" viewBox="0 0 24 24"' in svg
    assert '<symbol id="ui-badge" viewBox="0 0 20 20"' in svg
    assert 'id="ui-badge__g1"' in svg
    assert 'fill="url(#ui-badge__g1)"' in svg
    assert 'stroke="currentColor"' in svg


def test_compile_sprite_strips_script_tags() -> None:
    dirty = {"evil": '<svg viewBox="0 0 24 24"><script>x()</script><circle cx="12" cy="12" r="8"/></svg>'}
    res = compile_sprite(dirty)
    assert "<script" not in res["sprite_svg"].lower()
    assert "<circle" in res["sprite_svg"]


def test_list_sprite_symbols_detects_duplicates() -> None:
    sprite = (
        '<svg xmlns="http://www.w3.org/2000/svg">'
        '<symbol id="a" viewBox="0 0 24 24"><path d="M0 0"/></symbol>'
        '<symbol id="a" viewBox="0 0 24 24"><path d="M1 1"/></symbol>'
        "</svg>"
    )
    info = list_sprite_symbols(sprite)
    assert info["symbol_count"] == 2
    assert info["duplicate_ids"] == ["a"]


def test_build_usage_snippets() -> None:
    res = build_usage_snippets(["ui-home", "#ui-badge"], size=20, external_file="icons.svg")
    assert res["count"] == 2
    assert '<use href="icons.svg#ui-home"/>' in res["snippets"]["ui-home"]
    assert '<use href="icons.svg#ui-badge"/>' in res["snippets"]["ui-badge"]


def test_render_sprite_gallery_zero_cdn() -> None:
    out = render_sprite_gallery(ICONS, prefix="ic-", title="Demo <Icons>")
    doc = out["html"]
    assert "&lt;Icons&gt;" in doc
    assert "cdn." not in doc
    assert "<script" not in doc.lower()
    assert 'href="#ic-home"' in doc


def test_rejects_dtd_and_invalid_inputs() -> None:
    with pytest.raises(ValueError):
        compile_sprite({"x": '<!DOCTYPE svg><svg viewBox="0 0 24 24"></svg>'})
    with pytest.raises(ValueError):
        compile_sprite({})
    with pytest.raises(ValueError):
        build_usage_snippets([])
    with pytest.raises(ValueError):
        compile_sprite({"a-b": '<svg/>', "a b": '<svg/>'})


def test_list_sprite_symbols_roundtrip() -> None:
    compiled = compile_sprite(ICONS, prefix="s-")
    listed = list_sprite_symbols(compiled["sprite_svg"])
    assert listed["symbol_count"] == 2
    assert listed["duplicate_ids"] == []


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("compile_sprite", {"icons": ICONS})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("unknown", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
