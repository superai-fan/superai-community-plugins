"""Tests for summary-tree-index plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import summary_tree_index as mod

SECTIONS = [
    {"title": "BM25", "text": "BM25 scores documents using term frequency and IDF normalization across an inverted index."},
    {"title": "RRF", "text": "Reciprocal Rank Fusion combines multiple retrieval rankings cleanly without score calibration."},
    {"title": "Decay", "text": "Memory decay applies Ebbinghaus forgetting curves to rank stale entries for pruning."},
    {"title": "Sharding", "text": "Consistent hashing rings distribute multi-tenant memory keys across balanced storage shards."},
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-summary-tree-index"
    assert manifest["slug"] == "summary-tree-index"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_build_tree_from_sections() -> None:
    tree = mod.build_tree(sections=SECTIONS, branch_factor=2, summary_sentences=1)
    assert tree["leaf_count"] == 4
    assert tree["levels"] == 3
    assert len(tree["root_ids"]) == 1
    root = tree["nodes"][tree["root_ids"][0]]
    assert len(root["children"]) == 2
    assert len(root["keywords"]) > 0


def test_build_tree_from_raw_text() -> None:
    raw = "\n\n".join(s["text"] for s in SECTIONS)
    tree = mod.build_tree(text=raw, chunk_tokens=20, branch_factor=2)
    assert tree["leaf_count"] >= 3
    assert tree["levels"] >= 2


def test_retrieve_coarse_to_fine_budget() -> None:
    tree = mod.build_tree(sections=SECTIONS, branch_factor=2, summary_sentences=1)
    res = mod.retrieve_coarse_to_fine("consistent hashing shards", tree=tree, token_budget=60, beam_width=2)
    assert res["used_tokens"] <= 60
    assert res["selected_count"] >= 1
    assert any("Sharding" in s["text"] or "hashing" in s["text"].lower() for s in res["selected"])


def test_summarize_level() -> None:
    lvl = mod.summarize_level(level=1, sections=SECTIONS, branch_factor=2)
    assert lvl["requested_level"] == 1
    assert lvl["node_count"] == 2
    assert all(n["level"] == 1 for n in lvl["nodes"])


def test_flatten_tree_order() -> None:
    flat = mod.flatten_tree(sections=SECTIONS, branch_factor=2)
    levels = [n["level"] for n in flat["nodes"]]
    assert levels == sorted(levels, reverse=True)
    assert flat["node_count"] == 7


def test_tree_stats_compression() -> None:
    st = mod.tree_stats(sections=SECTIONS, branch_factor=2)
    assert st["leaf_count"] == 4
    assert st["levels"] == 3
    assert 0.0 < st["root_compression_ratio"] <= 1.0
    assert len(st["root_keywords"]) > 0


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("build_tree", {})["ok"] is False
    assert mod.handle_tool("build_tree", {"sections": SECTIONS, "branch_factor": 1})["ok"] is False
    assert mod.handle_tool("retrieve_coarse_to_fine", {"sections": SECTIONS, "query": "   "})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = {"sections": SECTIONS, "branch_factor": 2}
    assert mod.main(["--tool", "tree_stats", "--args", json.dumps(payload)]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["leaf_count"] == 4
