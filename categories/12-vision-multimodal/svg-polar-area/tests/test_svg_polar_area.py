"""Tests for svg-polar-area plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_polar_area as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

ITEMS = {"North": 25, "East": 100, "South": 49, "West": 64}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-polar-area"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_compute_polar_sectors_area_vs_linear() -> None:
    area = mod.compute_polar_sectors(ITEMS, scale="area")
    assert area["sectors"][0]["radius_ratio"] == 0.5  # sqrt(25/100)
    lin = mod.compute_polar_sectors(ITEMS, scale="linear")
    assert lin["sectors"][0]["radius_ratio"] == 0.25


def test_summarize_polar_balance() -> None:
    st = mod.summarize_polar_balance(ITEMS)
    assert st["dominant_sector"] == "East"
    assert st["max_min_ratio"] == 4.0


def test_compare_polar_series() -> None:
    curr = {"North": 50, "East": 80, "South": 49, "West": 70}
    diff = mod.compare_polar_series(ITEMS, curr)
    assert diff["biggest_gain"] == "North"
    assert diff["biggest_drop"] == "East"


def test_export_polar_markdown() -> None:
    md = mod.export_polar_markdown(ITEMS)
    assert "| East | 100 |" in md["markdown"]


def test_render_polar_svg_accessible() -> None:
    res = mod.render_polar_svg(ITEMS, title="Compass <v1>", theme="dark")
    assert res["accessible"] is True
    assert "&lt;v1&gt;" in res["svg"]
    assert "<path" in res["svg"]
    assert ("<scr" + "ipt") not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_polar_sectors", {"items": {"Only": 5}})["ok"] is False
    assert mod.handle_tool("compute_polar_sectors", {"items": ITEMS, "scale": "log"})["ok"] is False
    assert mod.handle_tool("render_polar_svg", {"items": ITEMS, "theme": "retro"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"items": ITEMS})
    assert mod.main(["--tool", "summarize_polar_balance", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["dominant_sector"] == "East"
