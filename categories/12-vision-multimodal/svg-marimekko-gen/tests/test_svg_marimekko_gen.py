"""Tests for svg-marimekko-gen plugin."""

from __future__ import annotations

import json
import math
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_marimekko_gen as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

CATS = ["North", "South", "East"]
SERIES = [
    {"name": "Web", "values": [60, 30, 50]},
    {"name": "App", "values": [40, 70, 50]},
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-marimekko-gen"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_compute_marimekko_stats() -> None:
    st = mod.compute_marimekko_stats(CATS, SERIES)
    assert st["grand_total"] == 300.0
    assert st["largest_cell"]["series"] == "App"


def test_compute_mosaic_layout_area() -> None:
    lay = mod.compute_mosaic_layout(CATS, SERIES, width=600, height=300)
    area = sum(r["width"] * r["height"] for r in lay["rects"])
    assert math.isclose(area, 600 * 300, rel_tol=1e-2)


def test_compute_independence_residuals() -> None:
    res = mod.compute_independence_residuals(CATS, SERIES)
    assert res["strongest_deviation"]["category"] in ("North", "South")
    assert len(res["cells"]) == 6


def test_render_marimekko_svg_accessible() -> None:
    res = mod.render_marimekko_svg(CATS, SERIES, title="Mix <Q1>", theme="dark")
    assert res["accessible"] is True
    assert "&lt;Q1&gt;" in res["svg"]
    assert "<script" not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_export_mosaic_markdown() -> None:
    res = mod.export_mosaic_markdown(CATS, SERIES)
    assert "| Web |" in res["markdown"]
    assert "| App |" in res["markdown"]


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_marimekko_stats", {"categories": [], "series": SERIES})["ok"] is False
    assert mod.handle_tool("compute_marimekko_stats", {"categories": CATS, "series": [{"name": "X", "values": [1]}]})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"categories": CATS, "series": SERIES})
    assert mod.main(["--tool", "compute_marimekko_stats", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["grand_total"] == 300.0
