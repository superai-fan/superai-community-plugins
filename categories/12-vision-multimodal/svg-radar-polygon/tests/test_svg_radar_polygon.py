"""Tests for svg-radar-polygon plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_radar_polygon as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

AXES = [
    {"label": "Speed", "min": 0, "max": 100},
    {"label": "Accuracy", "min": 0, "max": 100},
    {"label": "Latency", "min": 0, "max": 200, "invert": True},
    {"label": "Safety", "min": 0, "max": 10},
]
SERIES = [
    {"name": "Model A", "values": [70, 85, 100, 8]},
    {"name": "Model B", "values": [90, 80, 40, 9.5]},
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-radar-polygon"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_validate_and_normalize_inversion() -> None:
    v = mod.validate_radar_spec(AXES, SERIES)
    assert v["valid"] is True
    norm = mod.normalize_radar_data(AXES, SERIES)
    # Model B has lower latency (40 out of 200), inverted -> 0.8.
    assert norm["series"][1]["normalized"][2] == 0.8


def test_compute_radar_metrics() -> None:
    m = mod.compute_radar_metrics(AXES, SERIES)
    assert m["leader_by_area"] == "Model B"
    assert m["series"][0]["strongest_axis"] == "Accuracy"


def test_compare_profiles() -> None:
    cmp_res = mod.compare_profiles(AXES, SERIES, "Model A", "Model B")
    assert cmp_res["biggest_gain"] == "Latency"
    assert cmp_res["biggest_gap"] == "Accuracy"


def test_render_radar_svg_polygon_and_circle() -> None:
    poly = mod.render_radar_svg(AXES, SERIES, title="Bench <v1>", grid_shape="polygon", theme="dark")
    assert poly["accessible"] is True
    assert "&lt;v1&gt;" in poly["svg"]
    assert "<script" not in poly["svg"].lower()
    ET.fromstring(poly["svg"])

    circ = mod.render_radar_svg(AXES, SERIES, grid_shape="circle", theme="light")
    ET.fromstring(circ["svg"])


def test_validation_errors() -> None:
    assert mod.validate_radar_spec(["A", "B"], [{"name": "X", "values": [1, 2]}])["valid"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("render_radar_svg", {"axes": AXES, "series": SERIES, "grid_shape": "hex"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"axes": AXES, "series": SERIES})
    assert mod.main(["--tool", "compute_radar_metrics", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["leader_by_area"] == "Model B"


def test_auto_bounds_string_axes() -> None:
    res = mod.normalize_radar_data(
        ["A", "B", "C"],
        [{"name": "S1", "values": [5, 10, 2]}, {"name": "S2", "values": [10, 10, 10]}],
    )
    assert res["series"][0]["normalized"] == [0.5, 1.0, 0.2]
    assert res["series"][1]["normalized"] == [1.0, 1.0, 1.0]
