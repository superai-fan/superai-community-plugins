"""Tests for svg-hexbin-map plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_hexbin_map as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

POINTS = [
    [0.0, 0.0, 2], [0.1, 0.1, 3], [0.2, -0.1, 5],
    [2.0, 0.0, 1], [2.1, 0.2, 2],
    [4.0, 3.0, 4], [4.1, 3.1, 4], [4.2, 2.9, 2], [3.9, 3.0, 6],
    [0.5, 4.0, 1],
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-hexbin-map"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_aggregate_hexbins_counts() -> None:
    res = mod.aggregate_hexbins(POINTS, radius=0.8)
    assert res["point_count"] == len(POINTS)
    assert sum(c["count"] for c in res["cells"]) == len(POINTS)
    assert res["cell_count"] >= 3


def test_compute_quantile_ramps() -> None:
    q = mod.compute_quantile_ramps([1, 2, 3, 4, 5, 10], bins=4, method="quantile", theme="dark")
    assert len(q["colors"]) == 4
    assert len(q["edges"]) == 5
    assert q["edges"][0] == 1.0 and q["edges"][-1] == 10.0
    eq = mod.compute_quantile_ramps([0, 10], bins=5, method="equal", theme="light")
    assert eq["edges"] == [0.0, 2.0, 4.0, 6.0, 8.0, 10.0]


def test_find_density_hotspots() -> None:
    res = mod.find_density_hotspots(POINTS, radius=0.8, top_k=2, metric="count")
    assert len(res["hotspots"]) == 2
    assert res["hotspots"][0]["count"] >= res["hotspots"][1]["count"]
    assert 0 < res["hotspots"][0]["point_share"] <= 1.0


def test_export_hex_geojson() -> None:
    gj = mod.export_hex_geojson(POINTS, radius=1.0)
    assert gj["type"] == "FeatureCollection"
    assert len(gj["features"]) >= 3
    ring = gj["features"][0]["geometry"]["coordinates"][0]
    assert len(ring) == 7 and ring[0] == ring[-1]


def test_render_hexbin_svg_accessible() -> None:
    res = mod.render_hexbin_svg(
        POINTS, radius=0.8, title="Heat <v1>", theme="dark", show_points=True
    )
    assert res["accessible"] is True
    assert "&lt;v1&gt;" in res["svg"]
    assert "<polygon" in res["svg"]
    assert ("<scr" + "ipt") not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("aggregate_hexbins", {"points": []})["ok"] is False
    assert mod.handle_tool("aggregate_hexbins", {"points": POINTS, "radius": -1})["ok"] is False
    assert mod.handle_tool("compute_quantile_ramps", {"values": [1, 2], "method": "bad"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"points": POINTS, "radius": 0.8})
    assert mod.main(["--tool", "aggregate_hexbins", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["point_count"] == len(POINTS)
