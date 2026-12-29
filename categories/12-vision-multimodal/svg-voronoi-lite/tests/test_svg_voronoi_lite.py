"""Tests for svg-voronoi-lite plugin."""

from __future__ import annotations

import json
import math
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_voronoi_lite as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

SITES = [
    {"id": "A", "x": 100, "y": 100},
    {"id": "B", "x": 380, "y": 100},
    {"id": "C", "x": 240, "y": 260},
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-voronoi-lite"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_compute_voronoi_cells_area_conservation() -> None:
    res = mod.compute_voronoi_cells(SITES, width=500, height=360)
    assert res["cell_count"] == 3
    area_sum = sum(c["area"] for c in res["cells"])
    assert math.isclose(area_sum, 500 * 360, rel_tol=1e-2)


def test_find_nearest_site() -> None:
    q = mod.find_nearest_site(SITES, [{"x": 105, "y": 105}, {"x": 240, "y": 250}])
    assert q["results"][0]["nearest_id"] == "A"
    assert q["results"][1]["nearest_id"] == "C"


def test_relax_lloyd_step_improves_uniformity() -> None:
    skewed = [{"id": "S1", "x": 20, "y": 20}, {"id": "S2", "x": 40, "y": 25}, {"id": "S3", "x": 450, "y": 300}]
    before = mod.compute_partition_stats(skewed, width=500, height=360)
    after = mod.relax_lloyd_step(skewed, width=500, height=360, iterations=5)
    assert after["uniformity_score"] >= before["uniformity_score"]


def test_compute_partition_stats() -> None:
    st = mod.compute_partition_stats(SITES, width=500, height=360)
    assert st["cell_count"] == 3
    assert st["min_site_separation"] > 100.0


def test_render_voronoi_svg_accessible() -> None:
    res = mod.render_voronoi_svg(SITES, title="Zones <v1>", theme="dark")
    assert res["accessible"] is True
    assert "&lt;v1&gt;" in res["svg"]
    assert "<script" not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_voronoi_cells", {"sites": []})["ok"] is False
    assert mod.handle_tool("render_voronoi_svg", {"sites": SITES, "theme": "neon"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"sites": SITES})
    assert mod.main(["--tool", "compute_partition_stats", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["cell_count"] == 3
