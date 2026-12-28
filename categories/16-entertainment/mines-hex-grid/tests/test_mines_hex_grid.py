"""Unit tests for mines-hex-grid plugin."""

from __future__ import annotations

import xml.etree.ElementTree as ET

import pytest

from src.mines_hex_grid import (
    PLUGIN_ID,
    TOOL_SPEC,
    export_hex_svg,
    handle_tool_call,
    hex_astar_path,
    hex_geometry_query,
    hex_line_of_sight,
)


def test_hex_convert_distance_and_neighbors() -> None:
    conv = hex_geometry_query("convert", [2, -1])
    assert conv["cube"] == [2, -1, -1]
    assert sum(conv["cube"]) == 0

    dist = hex_geometry_query("distance", [0, 0], target=[2, -1])
    assert dist["distance"] == 2

    nb = hex_geometry_query("neighbors", [0, 0])
    assert len(nb["neighbors"]) == 6


def test_hex_ring_and_spiral_counts() -> None:
    ring2 = hex_geometry_query("ring", [0, 0], radius=2)
    assert ring2["count"] == 12
    spiral2 = hex_geometry_query("spiral", [0, 0], radius=2)
    assert spiral2["count"] == 19  # 1 + 6 + 12


def test_hex_line_of_sight_clear_and_blocked() -> None:
    clear = hex_line_of_sight([-2, 0], [2, 0])
    assert clear["clear"] is True
    assert clear["distance"] == 4
    assert len(clear["line"]) == 5

    blocked = hex_line_of_sight([-2, 0], [2, 0], obstacles=[[0, 0]])
    assert blocked["clear"] is False
    assert blocked["blocked_by"] == [0, 0]


def test_hex_astar_detours_around_wall() -> None:
    res = hex_astar_path([-2, 0], [2, 0], radius=3, obstacles=[[0, 0], [0, -1], [0, 1]])
    assert res["reachable"] is True
    assert res["steps"] > 4
    assert [0, 0] not in res["path"]


def test_hex_astar_respects_terrain_costs() -> None:
    # Expensive center tile pushes path around (0,0)
    res = hex_astar_path([-1, 0], [1, 0], radius=2, costs={"0,0": 10.0})
    assert res["reachable"] is True
    assert [0, 0] not in res["path"]
    assert res["total_cost"] == 3.0


def test_hex_astar_unreachable_when_surrounded() -> None:
    ring1 = hex_geometry_query("ring", [0, 0], radius=1)["cells"]
    res = hex_astar_path([0, 0], [2, 0], radius=2, obstacles=ring1)
    assert res["reachable"] is False


def test_export_hex_svg_zero_cdn() -> None:
    p = hex_astar_path([-2, 0], [2, 0], radius=2, obstacles=[[0, 0]])
    out = export_hex_svg(radius=2, obstacles=[[0, 0]], path=p["path"], title="Battle <Hex>")
    assert out["zero_cdn"] is True
    assert out["cell_count"] == 19
    assert "<polyline " in out["svg"]
    ET.fromstring(out["svg"])


def test_handle_tool_call_and_errors() -> None:
    assert PLUGIN_ID == "superai-mines-hex-grid"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("hex_geometry_query", {"op": "distance", "center": [0, 0], "target": [1, 1]})
    assert out["distance"] == 2
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad", {})
    with pytest.raises(ValueError, match="Unsupported op"):
        hex_geometry_query("warp", [0, 0])
    with pytest.raises(ValueError, match="outside the hex map"):
        hex_astar_path([0, 0], [5, 0], radius=2)
