"""Tests for pixel-grid-codec plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pixel_grid_codec as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

HEART = [
    ".R.R.",
    "RRRRR",
    ".RRR.",
    "..R..",
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-pixel-grid-codec"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_render_pixel_svg_run_merging() -> None:
    merged = mod.render_pixel_svg(HEART, pixel_size=10, merge_runs=True, show_grid=True, title="Heart <1>")
    raw = mod.render_pixel_svg(HEART, pixel_size=10, merge_runs=False)
    assert merged["rect_count"] < raw["rect_count"]
    assert "&lt;1&gt;" in merged["svg"]
    ET.fromstring(merged["svg"])


def test_transform_grid_operations() -> None:
    mh = mod.transform_grid(["AB", "CD"], "mirror_h")
    assert mh["rows"] == ["BA", "DC"]

    mv = mod.transform_grid(["AB", "CD"], "mirror_v")
    assert mv["rows"] == ["CD", "AB"]

    r90 = mod.transform_grid(["AB", "CD"], "rotate_90")
    assert r90["rows"] == ["CA", "DB"]

    r270 = mod.transform_grid(["AB", "CD"], "rotate_270")
    assert r270["rows"] == ["BD", "AC"]

    up = mod.transform_grid(["#."], "upscale", factor=2)
    assert up["rows"] == ["##..", "##.."]

    crop = mod.transform_grid(["....", ".#..", "...."], "crop_trim")
    assert crop["rows"] == ["#"]


def test_rle_roundtrip() -> None:
    enc = mod.rle_codec("encode", HEART)
    assert enc["compression_ratio"] <= 1.0
    dec = mod.rle_codec("decode", enc["rows"])
    assert dec["rows"] == HEART


def test_extract_histogram_and_symmetry() -> None:
    hist = mod.extract_histogram(HEART)
    assert hist["opaque_pixels"] == 11
    assert hist["symmetric_horizontal"] is True
    assert hist["symmetric_vertical"] is False
    assert hist["bounding_box"] == [0, 0, 5, 4]


def test_export_css_box_shadow() -> None:
    res = mod.export_css_box_shadow(HEART, pixel_size=4, class_name="heart-sprite")
    assert res["pixel_count"] == 11
    assert ".heart-sprite" in res["css"]
    assert "box-shadow:" in res["css"]


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("render_pixel_svg", {"rows": []})["ok"] is False
    assert mod.handle_tool("transform_grid", {"rows": HEART, "operation": "skew"})["ok"] is False
    assert mod.handle_tool("render_pixel_svg", {"rows": HEART, "palette": {"R": "not-hex"}})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"mode": "encode", "rows": HEART})
    assert mod.main(["--tool", "rle_codec", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert len(out["result"]["rows"]) == 4
