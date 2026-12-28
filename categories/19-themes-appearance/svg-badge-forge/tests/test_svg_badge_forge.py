"""Unit tests for superai-svg-badge-forge."""

from __future__ import annotations

import json

import pytest

from src.svg_badge_forge import (
    PLUGIN_ID,
    estimate_text_width,
    generate_badge_strip,
    generate_badge_svg,
    handle_tool_call,
    list_color_aliases,
    main,
)


def test_generate_badge_all_styles() -> None:
    for style in ("flat", "flat-square", "plastic"):
        res = generate_badge_svg("build", "passing", color="success", style=style)
        assert res["style"] == style
        assert res["svg"].startswith("<svg ")
        assert "<title>build: passing</title>" in res["svg"]
        assert res["label_contrast"] >= 4.5
        assert res["message_contrast"] >= 3.0


def test_bright_yellow_picks_dark_ink() -> None:
    res = generate_badge_svg("status", "beta", color="yellow")
    assert 'fill="#111827"' in res["svg"]
    assert res["message_contrast"] >= 7.0


def test_estimate_text_width_cjk_wider_than_latin() -> None:
    latin = estimate_text_width("abcd", font_size_px=11.0)
    cjk = estimate_text_width("状态徽章", font_size_px=11.0)
    assert cjk["cjk_count"] == 4
    assert cjk["estimated_width_px"] > latin["estimated_width_px"]


def test_generate_badge_strip() -> None:
    out = generate_badge_strip([
        {"label": "version", "message": "1.0.0", "color": "blue"},
        {"label": "审计", "message": "通过", "color": "success", "style": "flat-square"},
    ])
    assert out["count"] == 2
    assert out["total_width_px"] > 100
    assert "display:flex" in out["strip_html"]


def test_html_escapes_special_chars() -> None:
    res = generate_badge_svg("a<b", "c&d", color="#2563eb")
    assert "a&lt;b" in res["svg"]
    assert "c&amp;d" in res["svg"]


def test_list_color_aliases() -> None:
    aliases = list_color_aliases()
    assert "success" in aliases["aliases"]
    assert "flat-square" in aliases["styles"]


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        generate_badge_svg("", "ok")
    with pytest.raises(ValueError):
        generate_badge_svg("a", "b", style="glossy")
    with pytest.raises(ValueError):
        generate_badge_svg("a", "b", color="not-a-color")
    with pytest.raises(ValueError):
        generate_badge_strip([])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("generate_badge_svg", {"label": "tests", "message": "8 passed", "color": "success"})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("unknown", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
