"""Unit tests for conway-art-banner plugin."""

from __future__ import annotations

import pytest

from src.conway_art_banner import (
    PLUGIN_ID,
    TOOL_SPEC,
    compose_banner_card,
    draw_unicode_box,
    export_banner_html,
    handle_tool_call,
    render_ascii_banner,
)


def test_render_ascii_banner_basic_and_custom_glyph() -> None:
    res = render_ascii_banner("HI", glyph="@", spacing=2)
    assert res["height"] == 5
    assert "@" in res["banner"]
    assert res["unsupported_chars"] == []


def test_render_ascii_banner_with_border_and_fallback() -> None:
    res = render_ascii_banner("A~B", border="rounded")
    assert res["height"] == 7
    assert "╭" in res["banner"] and "╯" in res["banner"]
    assert res["unsupported_chars"] == ["~"]


def test_draw_unicode_box_cjk_display_width() -> None:
    box = draw_unicode_box("Hello\n你好世界", style="double", align="center", padding=1, title="Hi")
    lines = box["output"].splitlines()
    assert len(lines) == 4
    assert "╔" in lines[0] and "Hi" in lines[0]
    assert "╚" in lines[-1] and "╝" in lines[-1]


def test_draw_box_styles_and_alignment() -> None:
    for style in ("single", "double", "rounded", "heavy", "ascii"):
        b = draw_unicode_box("Test", style=style, align="right")
        assert b["style"] == style
        assert len(b["output"].splitlines()) == 3


def test_compose_banner_card_joins_header_and_body() -> None:
    card = compose_banner_card("OK", subtitle="Release v1.0", lines=["Fast", "Zero deps"], style="heavy")
    assert "┣" in card["card"] and "┫" in card["card"]
    assert "• Fast" in card["card"]
    assert "Release v1.0" in card["card"]


def test_export_banner_html_zero_cdn_and_escaped() -> None:
    out = export_banner_html("<BANNER & ART>", title="My <Title>")
    assert out["zero_cdn"] is True
    assert "My &lt;Title&gt;" in out["html"]
    assert "&lt;BANNER &amp; ART&gt;" in out["html"]
    assert "cdn." not in out["html"]


def test_banner_empty_and_glyph_validation() -> None:
    with pytest.raises(ValueError, match="cannot be empty"):
        render_ascii_banner("   ")
    with pytest.raises(ValueError, match="single character"):
        render_ascii_banner("HI", glyph="##")


def test_handle_tool_call_and_errors() -> None:
    assert PLUGIN_ID == "superai-conway-art-banner"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("draw_unicode_box", {"text": "Demo", "style": "ascii"})
    assert "+--------+" in out["output"]
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    with pytest.raises(ValueError, match="Unsupported box style"):
        draw_unicode_box("X", style="dotted")
