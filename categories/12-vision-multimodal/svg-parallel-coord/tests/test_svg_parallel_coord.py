"""Tests for svg-parallel-coord plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_parallel_coord as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

ROWS = [
    {"label": "M1", "group": "fast", "latency": 10, "cost": 2.0, "score": 80},
    {"label": "M2", "group": "fast", "latency": 20, "cost": 4.0, "score": 85},
    {"label": "M3", "group": "pro", "latency": 40, "cost": 8.0, "score": 95},
    {"label": "M4", "group": "pro", "latency": 50, "cost": 10.0, "score": 99},
]
DIMS = ["latency", "cost", "score"]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-parallel-coord"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_normalize_dimensions_and_invert() -> None:
    res = mod.normalize_dimensions(ROWS, DIMS, invert=["latency"])
    assert res["row_count"] == 4
    assert res["rows"][0]["norm"]["latency"] == 1.0
    assert res["rows"][3]["norm"]["latency"] == 0.0
    assert res["rows"][0]["norm"]["score"] == 0.0
    assert res["rows"][3]["norm"]["score"] == 1.0


def test_filter_cohort() -> None:
    res = mod.filter_cohort(ROWS, filters={"score": [85, 96]}, group=None)
    assert res["matched_count"] == 2
    assert res["matched_indices"] == [1, 2]
    assert res["pass_rate"] == 0.5
    grp = mod.filter_cohort(ROWS, group="pro")
    assert grp["matched_count"] == 2


def test_compute_axis_correlations() -> None:
    res = mod.compute_axis_correlations(ROWS, DIMS)
    assert res["matrix"]["latency"]["cost"] == 1.0
    assert res["mean_abs_adjacent"] > 0.95
    assert len(res["suggested_order"]) == 3


def test_render_parallel_svg_accessible() -> None:
    res = mod.render_parallel_svg(
        ROWS, DIMS, title="Models <v2>", theme="dark", highlight_group="pro"
    )
    assert res["accessible"] is True
    assert res["highlighted_count"] == 2
    assert "&lt;v2&gt;" in res["svg"]
    assert ("<scr" + "ipt") not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_export_polyline_coords_missing_value() -> None:
    rows = [{"label": "Partial", "latency": 10, "cost": None, "score": 90}, ROWS[3]]
    res = mod.export_polyline_coords(rows, DIMS, width=600, height=360)
    assert len(res["polylines"][0]["points"]) == 2
    assert len(res["axes"]) == 3


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("normalize_dimensions", {"rows": [], "dimensions": DIMS})["ok"] is False
    assert mod.handle_tool("normalize_dimensions", {"rows": ROWS, "dimensions": ["only_one"]})["ok"] is False
    assert mod.handle_tool("render_parallel_svg", {"rows": ROWS, "dimensions": DIMS, "theme": "neon"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"rows": ROWS, "dimensions": DIMS, "group": "fast"})
    assert mod.main(["--tool", "filter_cohort", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["matched_count"] == 2
