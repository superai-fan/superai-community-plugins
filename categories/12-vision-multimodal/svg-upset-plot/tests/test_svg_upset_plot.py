"""Tests for svg-upset-plot plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_upset_plot as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

SETS = {
    "Web": ["u1", "u2", "u3", "u4"],
    "Mobile": ["u2", "u3", "u5"],
    "API": ["u3", "u4", "u6"],
    "CLI": ["u4", "u7"],
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-upset-plot"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_compute_upset_intersections() -> None:
    res = mod.compute_upset_intersections(SETS, sort_by="size")
    assert res["set_count"] == 4
    assert res["total_union"] == 7
    assert sum(r["count"] for r in res["intersections"]) == 7


def test_filter_upset_subsets() -> None:
    res = mod.filter_upset_subsets(SETS, min_degree=2, include_set="Web")
    assert res["matched_count"] >= 2
    assert all("Web" in r["members"] and r["degree"] >= 2 for r in res["intersections"])


def test_summarize_set_exclusivity() -> None:
    ex = mod.summarize_set_exclusivity(SETS)
    assert len(ex["sets"]) == 4
    assert "Web|Mobile" in ex["jaccard"]


def test_export_upset_markdown() -> None:
    md = mod.export_upset_markdown(SETS, max_intersections=5)
    assert "| Intersection | Degree |" in md["markdown"]


def test_render_upset_svg_accessible() -> None:
    res = mod.render_upset_svg(SETS, title="Overlap <4 Sets>", theme="dark")
    assert res["accessible"] is True
    assert "&lt;4 Sets&gt;" in res["svg"]
    assert "<circle" in res["svg"]
    assert ("<scr" + "ipt") not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_upset_intersections", {"sets": {"Only": ["a"]}})["ok"] is False
    assert mod.handle_tool("compute_upset_intersections", {"sets": {"A": [], "B": []}})["ok"] is False
    assert mod.handle_tool("render_upset_svg", {"sets": SETS, "theme": "retro"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"sets": SETS})
    assert mod.main(["--tool", "compute_upset_intersections", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["total_union"] == 7
