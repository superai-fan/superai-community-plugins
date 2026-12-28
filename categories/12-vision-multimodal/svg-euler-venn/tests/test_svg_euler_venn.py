"""Tests for svg-euler-venn plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_euler_venn as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

TWO_SETS = {"Search": ["u1", "u2", "u3", "u4"], "Chat": ["u3", "u4", "u5", "u6", "u7"]}
THREE_REGIONS = {"only_a": 10, "only_b": 12, "only_c": 8, "ab": 4, "ac": 3, "bc": 5, "abc": 2}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-euler-venn"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_compute_set_regions_two_and_three() -> None:
    r2 = mod.compute_set_regions(sets=TWO_SETS)
    assert r2["regions"] == {"only_a": 2, "only_b": 3, "ab": 2}
    assert r2["total_union"] == 7
    assert r2["jaccard"]["Search|Chat"] == round(2 / 7, 4)

    r3 = mod.compute_set_regions(regions=THREE_REGIONS, labels=["Web", "Mobile", "API"])
    assert r3["set_count"] == 3
    assert r3["total_union"] == 44


def test_solve_two_set_geometry() -> None:
    ov = mod.solve_two_set_geometry(50, 30, 10)
    assert ov["relationship"] == "overlap"
    assert ov["area_error"] < 0.01
    disj = mod.solve_two_set_geometry(20, 20, 0)
    assert disj["relationship"] == "disjoint"
    sub = mod.solve_two_set_geometry(40, 10, 10)
    assert sub["relationship"] == "subset"


def test_analyze_set_overlaps() -> None:
    res = mod.analyze_set_overlaps(regions={"only_a": 0, "only_b": 15, "ab": 5}, labels=["Mini", "Full"])
    assert "Mini_subset_of_Full" in res["flags"]
    assert res["exclusivity"]["Mini"] == 0.0


def test_export_region_table() -> None:
    res = mod.export_region_table(sets=TWO_SETS)
    assert len(res["rows"]) == 3
    assert "| Search only |" in res["markdown"]


def test_render_venn_svg_two_and_three() -> None:
    s2 = mod.render_venn_svg(sets=TWO_SETS, title="Overlap <2>", theme="dark")
    assert s2["accessible"] is True
    assert "&lt;2&gt;" in s2["svg"]
    assert ("<scr" + "ipt") not in s2["svg"].lower()
    ET.fromstring(s2["svg"])

    s3 = mod.render_venn_svg(regions=THREE_REGIONS, labels=["Web", "App", "CLI"], theme="light")
    assert s3["set_count"] == 3
    ET.fromstring(s3["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_set_regions", {})["ok"] is False
    assert mod.handle_tool("solve_two_set_geometry", {"size_a": 5, "size_b": 10, "overlap": 8})["ok"] is False
    assert mod.handle_tool("render_venn_svg", {"sets": TWO_SETS, "theme": "retro"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"sets": TWO_SETS})
    assert mod.main(["--tool", "compute_set_regions", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["total_union"] == 7
