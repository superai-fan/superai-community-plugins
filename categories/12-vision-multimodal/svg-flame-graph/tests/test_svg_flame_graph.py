"""Tests for svg-flame-graph plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_flame_graph as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

FOLDED = "\n".join([
    "main;handle;db_query 40",
    "main;handle;serialize 20",
    "main;parse;tokenize 15",
    "main;parse;validate 5",
    "main;gc_sweep 20",
])


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-flame-graph"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_parse_folded_stacks() -> None:
    res = mod.parse_folded_stacks(FOLDED)
    assert res["total_samples"] == 100
    assert res["max_depth"] == 3
    assert res["tree"]["name"] == "all"


def test_build_flame_frames_icicle_and_prune() -> None:
    res = mod.build_flame_frames(FOLDED, layout="icicle", min_pct=10.0)
    assert res["layout"] == "icicle"
    assert all(f["name"] != "validate" for f in res["frames"])


def test_search_stack_frames() -> None:
    res = mod.search_stack_frames(FOLDED, "db_")
    assert res["matched_samples"] == 40
    assert res["matched_pct"] == 40.0


def test_summarize_hotspots() -> None:
    res = mod.summarize_hotspots(FOLDED, top_k=2)
    assert res["hotspots"][0]["name"] == "db_query"
    assert res["hotspots"][0]["pct"] == 40.0
    assert res["deepest_stack"]["depth"] == 3


def test_render_flame_svg_accessible() -> None:
    res = mod.render_flame_svg(
        FOLDED, layout="flame", search="parse", title="CPU <v1>", theme="dark"
    )
    assert res["accessible"] is True
    assert res["matched_pct"] == 20.0
    assert "&lt;v1&gt;" in res["svg"]
    assert ("<scr" + "ipt") not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("parse_folded_stacks", {"folded": ""})["ok"] is False
    assert mod.handle_tool("parse_folded_stacks", {"folded": "badline"})["ok"] is False
    assert mod.handle_tool("render_flame_svg", {"folded": FOLDED, "layout": "pie"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"folded": FOLDED, "top_k": 3})
    assert mod.main(["--tool", "summarize_hotspots", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["total_samples"] == 100
