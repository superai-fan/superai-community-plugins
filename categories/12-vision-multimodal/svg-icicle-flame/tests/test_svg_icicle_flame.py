"""Tests for svg-icicle-flame plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_icicle_flame as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

TREE = {
    "name": "repo",
    "children": [
        {"name": "src", "children": [{"name": "core", "size": 120}, {"name": "ui", "size": 80}]},
        {"name": "assets", "size": 140},
        {"name": "tests", "size": 60},
    ],
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-icicle-flame"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_compute_icicle_partition() -> None:
    part = mod.compute_icicle_partition(TREE)
    assert part["total_size"] == 400.0
    assert part["max_depth"] == 2
    assert part["rect_count"] == 6


def test_find_heavy_subtrees() -> None:
    hv = mod.find_heavy_subtrees(TREE, top_k=2, leaves_only=True)
    assert hv["items"][0]["name"] == "assets"
    assert hv["items"][1]["name"] == "core"


def test_summarize_tree_balance() -> None:
    bal = mod.summarize_tree_balance(TREE)
    assert bal["leaf_count"] == 4
    assert bal["max_depth"] == 2


def test_export_icicle_markdown() -> None:
    md = mod.export_icicle_markdown(TREE, top_k=3)
    assert "| repo/src |" in md["markdown"]


def test_render_icicle_svg_accessible() -> None:
    res = mod.render_icicle_svg(TREE, title="Disk <MB>", theme="dark")
    assert res["accessible"] is True
    assert "&lt;MB&gt;" in res["svg"]
    assert "<rect" in res["svg"]
    assert ("<scr" + "ipt") not in res["svg"].lower()
    ET.fromstring(res["svg"])


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("compute_icicle_partition", {"tree": {"name": "empty", "size": 0}})["ok"] is False
    assert mod.handle_tool("compute_icicle_partition", {"tree": {"size": 10}})["ok"] is False
    assert mod.handle_tool("render_icicle_svg", {"tree": TREE, "theme": "retro"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"tree": TREE})
    assert mod.main(["--tool", "summarize_tree_balance", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["total_size"] == 400.0
