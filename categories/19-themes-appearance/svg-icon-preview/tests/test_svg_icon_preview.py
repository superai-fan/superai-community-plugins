"""Unit tests for superai-svg-icon-preview."""

from __future__ import annotations

import json

import pytest

from src.svg_icon_preview import (
    PLUGIN_ID,
    filter_icons_by_tag,
    handle_tool_call,
    main,
    render_catalog_markdown,
    render_contact_sheet_html,
    summarize_icon_library,
)

LIB = {
    "arrow-left": '<svg viewBox="0 0 24 24" stroke="currentColor" stroke-width="2"><path d="M15 18l-6-6 6-6"/></svg>',
    "arrow-right": '<svg viewBox="0 0 24 24" stroke="currentColor" stroke-width="2"><path d="M9 18l6-6-6-6"/></svg>',
    "clock": '<svg viewBox="0 0 24 24" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>',
}


def test_summarize_icon_library_counts() -> None:
    res = summarize_icon_library(LIB)
    assert res["icon_count"] == 3
    assert res["unique_viewboxes"] == ["0 0 24 24"]
    assert res["total_bytes"] > 100


def test_render_contact_sheet_html_zero_cdn_zero_js() -> None:
    out = render_contact_sheet_html(LIB, title="UI <Icons>", icon_px=32, include_dark_row=True)
    doc = out["html"]
    assert "&lt;Icons&gt;" in doc
    assert "preview dark" in doc
    assert "cdn." not in doc
    assert "<script" not in doc.lower()


def test_render_contact_sheet_strips_script_and_handlers() -> None:
    dirty = {"bad": '<svg viewBox="0 0 24 24" onclick="boom()"><script>x()</script><circle cx="12" cy="12" r="8"/></svg>'}
    out = render_contact_sheet_html(dirty)
    assert "<script" not in out["html"].lower()
    assert "onclick" not in out["html"].lower()


def test_render_catalog_markdown() -> None:
    out = render_catalog_markdown(LIB, title="Icons v1")
    assert "# Icons v1" in out["markdown"]
    assert "| `clock` |" in out["markdown"]


def test_filter_icons_by_tag() -> None:
    res = filter_icons_by_tag(LIB, "arrow")
    assert res["match_count"] == 2
    assert res["matched_names"] == ["arrow-left", "arrow-right"]


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        summarize_icon_library({})
    with pytest.raises(ValueError):
        render_contact_sheet_html(LIB, icon_px=8)
    with pytest.raises(ValueError):
        filter_icons_by_tag(LIB, "   ")
    with pytest.raises(ValueError):
        summarize_icon_library({"bad": '<!DOCTYPE svg><svg viewBox="0 0 24 24"/>'})


def test_light_only_contact_sheet() -> None:
    out = render_contact_sheet_html(LIB, include_dark_row=False)
    assert 'class="preview dark"' not in out["html"]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("summarize_icon_library", {"icons": LIB})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("unknown", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
