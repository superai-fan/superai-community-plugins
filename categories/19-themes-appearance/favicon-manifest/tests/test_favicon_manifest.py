"""Unit tests for superai-favicon-manifest."""

from __future__ import annotations

import json

import pytest

from src.favicon_manifest import (
    PLUGIN_ID,
    audit_head_tags,
    audit_icon_inventory,
    check_maskable_safezone,
    generate_head_snippet,
    handle_tool_call,
    main,
)


def test_generate_head_snippet_passes_own_audit() -> None:
    snippet = generate_head_snippet(light_color="#ffffff", dark_color="#0f172a", base_path="/assets")
    audit = audit_head_tags(snippet["snippet"])
    assert audit["score"] == 100
    assert audit["has_svg_icon"] is True
    assert audit["has_apple_touch_icon"] is True
    assert audit["has_manifest"] is True
    assert audit["dark_theme_parity"] is True


def test_audit_head_tags_flags_missing_and_invalid() -> None:
    bad_html = '<head><meta name="theme-color" content="blue"></head>'
    res = audit_head_tags(bad_html)
    codes = {f["code"] for f in res["findings"]}
    assert "missing_favicon" in codes
    assert "invalid_theme_color" in codes
    assert "missing_dark_theme_color" in codes
    assert res["score"] < 50


def test_audit_icon_inventory_complete_vs_incomplete() -> None:
    good = audit_icon_inventory([
        {"src": "/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
        {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
    ])
    assert good["score"] == 100
    assert good["ready"] is True

    bad = audit_icon_inventory([
        {"src": "/wide.png", "sizes": "200x100"},
    ])
    codes = {f["code"] for f in bad["findings"]}
    assert "non_square_icon" in codes
    assert "missing_192x192" in codes
    assert "missing_512x512" in codes
    assert "missing_maskable" in codes
    assert bad["ready"] is False


def test_check_maskable_safezone() -> None:
    safe = check_maskable_safezone(512, 384)
    assert safe["safe"] is True
    assert safe["safe_zone_max"] == pytest.approx(409.6, abs=0.1)

    clipped = check_maskable_safezone(512, 460)
    assert clipped["safe"] is False
    assert "exceeds" in clipped["advice"]


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        audit_head_tags("")
    with pytest.raises(ValueError):
        audit_icon_inventory([])
    with pytest.raises(ValueError):
        check_maskable_safezone(0, 100)
    with pytest.raises(ValueError):
        generate_head_snippet(light_color="white")


def test_audit_head_detects_missing_fallback_or_svg() -> None:
    png_only = '<link rel="icon" href="/favicon.png" type="image/png">'
    res = audit_head_tags(png_only)
    assert res["has_fallback_icon"] is True
    assert any(f["code"] == "missing_svg_favicon" for f in res["findings"])


def test_audit_icon_inventory_missing_src() -> None:
    res = audit_icon_inventory([{"sizes": "192x192", "type": "image/png"}])
    assert any(f["code"] == "missing_src" for f in res["findings"])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("check_maskable_safezone", {"icon_size": 512, "content_size": 360})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("unknown", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
