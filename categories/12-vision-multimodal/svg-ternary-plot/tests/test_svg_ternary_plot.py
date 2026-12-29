"""Tests for svg-ternary-plot plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_ternary_plot as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

AXES = ["Speed", "Quality", "Cost"]
POINTS = [
    {"label": "Lite", "group": "fast", "first": 70, "second": 20, "third": 10},
    {"label": "Pro", "group": "accurate", "first": 15, "second": 70, "third": 15},
    {"label": "Balanced", "group": "std", "first": 34, "second": 33, "third": 33},
    {"label": "Budget", "group": "fast", "first": 45, "second": 5, "third": 50},
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-ternary-plot"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_normalize_barycentric() -> None:
    res = mod.normalize_barycentric(POINTS, axes=AXES)
    assert res["point_count"] == 4
    for p in res["points"]:
        assert abs((p["a"] + p["b"] + p["c"]) - 1.0) < 0.002


def test_compute_mixture_centroid() -> None:
    c = mod.compute_mixture_centroid(POINTS, axes=AXES)
    assert c["overall"]["count"] == 4
    assert "fast" in c["groups"]


def test_classify_mixture_regions() -> None:
    cl = mod.classify_mixture_regions(POINTS, axes=AXES, dominance=0.5)
    assert cl["zone_counts"].get("Speed-dominant", 0) == 1
    assert cl["zone_counts"].get("balanced-center", 0) == 1


def test_export_ternary_markdown() -> None:
    md = mod.export_ternary_markdown(POINTS, axes=AXES)
    assert "| Lite | fast |" in md["markdown"]


def test_render_ternary_svg_accessible() -> None:
    res = mod.render_ternary_svg(POINTS, axes=AXES, title="Simplex <v1>", theme="dark")
    assert res["accessible"] is True
    assert "&lt;v1&gt;" in res["svg"]
    assert "<polygon" in res["svg"]
    assert ("<scr" + "ipt") not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("normalize_barycentric", {"points": []})["ok"] is False
    assert mod.handle_tool("normalize_barycentric", {"points": [[0, 0, 0]]})["ok"] is False
    assert mod.handle_tool("render_ternary_svg", {"points": POINTS, "theme": "retro"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"points": POINTS, "axes": AXES})
    assert mod.main(["--tool", "compute_mixture_centroid", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["overall"]["count"] == 4
