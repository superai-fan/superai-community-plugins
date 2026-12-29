"""Tests for taxonomy-tree-sync plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import taxonomy_tree_sync as mod

VALID_TREE = [
    {"id": "mem", "label": "Memory", "count": 2},
    {"id": "ret", "label": "Retrieval", "parent": "mem", "count": 3},
    {"id": "bm25", "label": "BM25", "parent": "ret", "count": 5},
    {"id": "rrf", "label": "RRF", "parent": "ret", "count": 4},
    {"id": "life", "label": "Lifecycle", "parent": "mem", "count": 1},
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-taxonomy-tree-sync"
    assert manifest["slug"] == "taxonomy-tree-sync"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_validate_tree_valid_and_max_depth() -> None:
    ok = mod.validate_tree(VALID_TREE, max_depth=3)
    assert ok["valid"] is True
    assert ok["observed_max_depth"] == 2
    assert ok["roots"] == ["mem"]

    shallow = mod.validate_tree(VALID_TREE, max_depth=1)
    assert shallow["valid"] is False
    assert len(shallow["depth_violations"]) == 2


def test_validate_tree_detects_cycles_orphans_and_dups() -> None:
    bad = [
        {"id": "a", "label": "Node", "parent": "b"},
        {"id": "b", "label": "Node", "parent": "a"},
        {"id": "c", "label": "Orphan", "parent": "missing"},
        {"id": "d", "label": "Dup", "parent": "root"},
        {"id": "e", "label": "dup", "parent": "root"},
        {"id": "root", "label": "Root"},
    ]
    res = mod.validate_tree(bad, check_global_duplicates=True)
    assert res["valid"] is False
    assert len(res["cycles"]) == 1
    assert res["orphans"][0]["id"] == "c"
    assert len(res["duplicate_siblings"]) == 1
    assert len(res["duplicate_global_labels"]) >= 1


def test_find_lca_same_and_cross_branch() -> None:
    lca1 = mod.find_lca(VALID_TREE, ["bm25", "rrf"])
    assert lca1["lca_id"] == "ret"
    assert lca1["lca_depth"] == 1

    lca2 = mod.find_lca(VALID_TREE, ["bm25", "life"])
    assert lca2["lca_id"] == "mem"
    assert lca2["lca_depth"] == 0


def test_rollup_counts_with_and_without_overrides() -> None:
    r1 = mod.rollup_counts(VALID_TREE)
    assert r1["root_total_count"] == 15
    assert r1["rollups"]["ret"]["total_count"] == 12
    assert r1["rollups"]["ret"]["descendant_count"] == 9

    r2 = mod.rollup_counts(VALID_TREE, item_counts={"bm25": 10})
    assert r2["rollups"]["ret"]["total_count"] == 17


def test_apply_tree_ops_reparent_and_merge() -> None:
    res = mod.apply_tree_ops(
        VALID_TREE,
        [
            {"op": "reparent", "node_id": "rrf", "new_parent": "life"},
            {"op": "merge", "source_id": "ret", "target_id": "life"},
        ],
    )
    assert res["operations_applied"] == 2
    by_id = {n["id"]: n for n in res["nodes"]}
    assert "ret" not in by_id
    assert by_id["bm25"]["parent"] == "life"
    assert by_id["life"]["count"] == 4


def test_export_tree_indented_and_json() -> None:
    txt = mod.export_tree(VALID_TREE, fmt="indented", include_counts=True)
    assert txt["format"] == "indented"
    assert "- Memory (mem) [direct=2, total=15]" in txt["text"]
    assert "    - BM25 (bm25)" in txt["text"]

    js = mod.export_tree(VALID_TREE, fmt="json", include_counts=False)
    assert js["format"] == "json"
    assert js["tree"][0]["id"] == "mem"
    assert "direct_count" not in js["tree"][0]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("apply_tree_ops", {"nodes": VALID_TREE, "operations": [{"op": "reparent", "node_id": "mem", "new_parent": "bm25"}]})["ok"] is False
    assert mod.handle_tool("find_lca", {"nodes": VALID_TREE, "node_ids": ["mem"]})["ok"] is False
    assert mod.handle_tool("export_tree", {"nodes": VALID_TREE, "format": "xml"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "validate_tree", "--args", json.dumps({"nodes": VALID_TREE})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["valid"] is True
