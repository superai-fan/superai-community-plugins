"""Tests for sprite-atlas-pack plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import sprite_atlas_pack as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

SPRITES = [
    {"id": "hero", "width": 64, "height": 96},
    {"id": "banner", "width": 120, "height": 32},
    {"id": "coin", "width": 24, "height": 24},
    {"id": "heart", "width": 24, "height": 24},
    {"id": "shield", "width": 32, "height": 40},
]


def _no_overlaps(frames: list[dict]) -> bool:
    for i in range(len(frames)):
        a = frames[i]
        for j in range(i + 1, len(frames)):
            b = frames[j]
            if a["x"] < b["x"] + b["width"] and a["x"] + a["width"] > b["x"] and a["y"] < b["y"] + b["height"] and a["y"] + a["height"] > b["y"]:
                return False
    return True


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-sprite-atlas-pack"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_pack_maxrects_and_no_overlap() -> None:
    res = mod.pack_atlas(SPRITES, algorithm="maxrects", padding=2, extrude=1, power_of_two=True)
    assert res["packed_count"] == len(SPRITES)
    assert res["unpacked_ids"] == []
    assert (res["width"] & (res["width"] - 1)) == 0
    assert (res["height"] & (res["height"] - 1)) == 0
    assert _no_overlaps(res["frames"])
    assert 0 < res["utilization"] <= 1.0


def test_pack_shelf_with_rotation_and_tight_fit() -> None:
    res = mod.pack_atlas(SPRITES, algorithm="shelf", padding=1, power_of_two=False, allow_rotation=True)
    assert res["packed_count"] == len(SPRITES)
    assert _no_overlaps(res["frames"])


def test_compare_algorithms() -> None:
    cmp_res = mod.compare_algorithms(SPRITES, padding=2, extrude=0, power_of_two=True)
    assert cmp_res["winner"] in ("shelf", "maxrects")
    assert cmp_res["best_utilization"] > 0


def test_export_css_map() -> None:
    res = mod.export_css_map(SPRITES[:3], image_name="ui.png", prefix="icon")
    assert ".icon-hero" in res["css"]
    assert "background-position:" in res["css"]
    assert 'url("ui.png")' in res["css"]


def test_export_json_map_uv_bounds() -> None:
    res = mod.export_json_map(SPRITES, image_name="sheet.png", allow_rotation=True)
    assert res["meta"]["image"] == "sheet.png"
    assert set(res["frames"].keys()) == {s["id"] for s in SPRITES}
    for fr in res["frames"].values():
        uv = fr["uv"]
        assert 0.0 <= uv["u0"] < uv["u1"] <= 1.0
        assert 0.0 <= uv["v0"] < uv["v1"] <= 1.0


def test_render_preview_svg_accessible() -> None:
    res = mod.render_preview_svg(SPRITES, extrude=1, theme="dark", title="Atlas <v1>")
    assert res["accessible"] is True
    assert "&lt;v1&gt;" in res["svg"]
    assert "<script" not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_errors_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("pack_atlas", {"sprites": []})["ok"] is False
    assert mod.handle_tool("pack_atlas", {"sprites": [{"id": "a", "width": 10, "height": 10}, {"id": "a", "width": 5, "height": 5}]})["ok"] is False
    assert mod.handle_tool("pack_atlas", {"sprites": [{"id": "x", "width": 0, "height": 10}]})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"sprites": SPRITES[:2]})
    assert mod.main(["--tool", "pack_atlas", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["packed_count"] == 2
