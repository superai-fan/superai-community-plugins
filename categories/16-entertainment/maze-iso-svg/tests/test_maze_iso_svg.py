"""Unit tests for maze-iso-svg."""

import pytest

from src.maze_iso_svg import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_iso_metrics,
    export_iso_html,
    generate_iso_room,
    handle_tool_call,
    render_iso_svg,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-maze-iso-svg"
    assert {t["name"] for t in TOOL_SPEC} == {
        "generate_iso_room",
        "render_iso_svg",
        "compute_iso_metrics",
        "export_iso_html",
    }


def test_generate_iso_room_deterministic() -> None:
    r1 = generate_iso_room(width=8, depth=7, theme="dungeon", pillar_count=2, seed=42)
    r2 = generate_iso_room(width=8, depth=7, theme="dungeon", pillar_count=2, seed=42)
    assert r1 == r2
    assert len(r1["heights"]) == 7
    assert len(r1["heights"][0]) == 8
    assert r1["heights"][r1["doorway"][0]][r1["doorway"][1]] == 1


def test_render_iso_svg_zero_cdn_and_polygons() -> None:
    heights = [
        [3, 3, 3, 3],
        [3, 1, 2, 3],
        [3, 1, 0, 1],
        [3, 1, 1, 1],
    ]
    out = render_iso_svg(heights, theme="temple", markers=[[1, 1]], title="Shrine")
    svg = out["svg"]
    assert svg.startswith("<svg") and 'xmlns="http://www.w3.org/2000/svg"' in svg
    assert "<polygon" in svg and "<circle" in svg
    assert "<script" not in svg.lower() and "cdn." not in svg.lower()


def test_compute_iso_metrics_connected_and_disconnected() -> None:
    conn = [
        [3, 3, 3],
        [3, 1, 2],
        [3, 1, 1],
    ]
    m1 = compute_iso_metrics(conn)
    assert m1["walkable_connected"] is True
    assert m1["walkable_tiles"] == 4

    disc = [
        [1, 3, 1],
        [3, 3, 3],
        [1, 3, 1],
    ]
    m2 = compute_iso_metrics(disc)
    assert m2["walkable_connected"] is False
    assert m2["component_count"] == 4


def test_export_iso_html_zero_cdn() -> None:
    out = export_iso_html(width=6, depth=6, theme="meadow", seed=12, title="Garden")
    low = out["html"].lower()
    assert "<!doctype html>" in low
    assert "<svg" in low
    assert "<script" not in low and "cdn." not in low


def test_all_themes_render_cleanly() -> None:
    room = generate_iso_room(width=5, depth=5, seed=3)
    for theme in ("dungeon", "meadow", "volcano", "glacier", "temple"):
        res = render_iso_svg(room["heights"], theme=theme)
        assert res["tile_count"] == 25


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="between 4 and 16"):
        generate_iso_room(width=2, depth=5)
    with pytest.raises(ValueError, match="Unknown theme"):
        render_iso_svg([[1, 1], [1, 1]], theme="neon_ultra")
    with pytest.raises(ValueError, match="between 0 and 5"):
        compute_iso_metrics([[9, 1], [1, 1]])


def test_handle_tool_call_dispatch() -> None:
    out = handle_tool_call("generate_iso_room", {"width": 6, "depth": 6, "seed": 5})
    assert out["width"] == 6
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
