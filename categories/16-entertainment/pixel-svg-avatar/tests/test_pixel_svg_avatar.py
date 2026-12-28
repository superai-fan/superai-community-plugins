"""Unit tests for pixel-svg-avatar plugin."""

from __future__ import annotations

import xml.etree.ElementTree as ET

import pytest

from src.pixel_svg_avatar import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_avatar_palette,
    export_avatar_gallery,
    generate_geometric_identicon,
    generate_pixel_avatar,
    handle_tool_call,
)


def test_pixel_avatar_is_deterministic_and_symmetric() -> None:
    a1 = generate_pixel_avatar("alice", grid_size=8, palette="cyber", symmetry="vertical")
    a2 = generate_pixel_avatar("alice", grid_size=8, palette="cyber", symmetry="vertical")
    assert a1 == a2
    rows = a1["ascii_preview"].splitlines()
    assert len(rows) == 8
    assert all(row == row[::-1] for row in rows)
    ET.fromstring(a1["svg"])


def test_pixel_avatar_quad_symmetry_and_12x12() -> None:
    av = generate_pixel_avatar("bob", grid_size=12, pixel_size=10, symmetry="quad", rounded=True)
    rows = av["ascii_preview"].splitlines()
    assert len(rows) == 12
    assert rows == rows[::-1]
    assert all(row == row[::-1] for row in rows)
    assert 'rx="2.0"' in av["svg"]
    ET.fromstring(av["svg"])


def test_geometric_identicon_valid_svg() -> None:
    g1 = generate_geometric_identicon("superai", size=128, palette="retro", rings=3)
    g2 = generate_geometric_identicon("superai", size=128, palette="retro", rings=3)
    assert g1 == g2
    assert g1["svg"].startswith("<svg ")
    assert "<polygon " in g1["svg"]
    ET.fromstring(g1["svg"])


def test_distinct_seeds_produce_different_hashes() -> None:
    x = generate_pixel_avatar("user-alpha")
    y = generate_pixel_avatar("user-beta")
    assert x["hash_hex"] != y["hash_hex"]
    assert x["svg"] != y["svg"]


def test_audit_avatar_palette_wcag_ratios() -> None:
    res = audit_avatar_palette("#000000", ["#ffffff", "#111111"])
    assert res["results"][0]["contrast_ratio"] == 21.0
    assert res["results"][0]["passes_aaa_7_0"] is True
    assert res["results"][1]["passes_aa_4_5"] is False
    assert res["all_ui_accessible"] is False


def test_export_avatar_gallery_zero_cdn_and_escaped() -> None:
    out = export_avatar_gallery(["alice", "bob<script>"], style="pixel", title="Team <Avatars>")
    assert out["zero_cdn"] is True
    assert out["count"] == 2
    assert "Team &lt;Avatars&gt;" in out["html"]
    assert "bob&lt;script&gt;" in out["html"]
    assert "https://" not in out["html"]


def test_export_geometric_gallery() -> None:
    out = export_avatar_gallery(["one", "two"], style="geometric", palette="pastel")
    assert out["count"] == 2
    assert "<polygon " in out["html"]


def test_handle_tool_call_and_errors() -> None:
    assert PLUGIN_ID == "superai-pixel-svg-avatar"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("generate_pixel_avatar", {"seed": "cli-test", "grid_size": 16})
    assert out["grid_size"] == 16
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    with pytest.raises(ValueError, match="grid_size"):
        generate_pixel_avatar("x", grid_size=10)
    with pytest.raises(ValueError, match="Invalid hex"):
        audit_avatar_palette("not-a-color", ["#ffffff"])
    with pytest.raises(ValueError, match="Unsupported palette"):
        generate_pixel_avatar("x", palette="neon_unknown")
