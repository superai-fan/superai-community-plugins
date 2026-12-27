"""Tests for geo-bounds-svg plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import geo_bounds_svg as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

FC = {
    "type": "FeatureCollection",
    "features": [
        {"type": "Feature", "properties": {"name": "Box"}, "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [2, 0], [2, 2], [0, 2], [0, 0]]]}},
        {"type": "Feature", "properties": {"name": "Route"}, "geometry": {"type": "LineString", "coordinates": [[0, 0], [1, 1], [2, 2]]}},
        {"type": "Feature", "properties": {"name": "Pin"}, "geometry": {"type": "Point", "coordinates": [1, 1]}},
    ],
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-geo-bounds-svg"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_bounds_and_centroid() -> None:
    res = mod.compute_bounds_centroid(FC)
    assert res["bbox"] == [0.0, 0.0, 2.0, 2.0]
    assert res["bbox_center"] == [1.0, 1.0]


def test_haversine_distance_and_bearing() -> None:
    # 1 degree along equator is ~111.195 km.
    res = mod.haversine_distance([[0.0, 0.0], [1.0, 0.0]])
    assert 111.0 < res["distance_km"] < 111.4
    assert 89.5 < res["initial_bearing_deg"] < 90.5


def test_polygon_area_and_winding() -> None:
    ccw = mod.polygon_area([[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]])
    assert ccw["winding"] == "CCW"
    assert ccw["area_km2"] > 12000.0

    cw = mod.polygon_area([[0, 0], [0, 1], [1, 1], [1, 0], [0, 0]])
    assert cw["winding"] == "CW"


def test_simplify_polyline() -> None:
    line = [[0, 0], [1, 0.01], [2, -0.01], [3, 0], [4, 0]]
    res = mod.simplify_polyline(line, tolerance=0.05)
    assert res["simplified_count"] == 2
    assert res["coords"] == [[0.0, 0.0], [4.0, 0.0]]


def test_render_geo_svg_projections() -> None:
    eq = mod.render_geo_svg(FC, projection="equirectangular", theme="dark", title="Map <1>")
    assert eq["accessible"] is True
    assert "&lt;1&gt;" in eq["svg"]
    ET.fromstring(eq["svg"])

    merc = mod.render_geo_svg(FC, projection="mercator", theme="light")
    ET.fromstring(merc["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("haversine_distance", {"coords": [[200, 0], [0, 0]]})["ok"] is False
    assert mod.handle_tool("polygon_area", {"ring": [[0, 0], [1, 1]]})["ok"] is False
    assert mod.handle_tool("render_geo_svg", {"geojson": FC, "projection": "globe"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"geojson": FC})
    assert mod.main(["--tool", "compute_bounds_centroid", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["bbox"] == [0.0, 0.0, 2.0, 2.0]
