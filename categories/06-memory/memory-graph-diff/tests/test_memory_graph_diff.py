"""Tests for memory-graph-diff plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import memory_graph_diff as mod

V1 = {
    "nodes": [
        {"id": "a", "label": "Alpha"},
        {"id": "b", "label": "Beta"},
        {"id": "c", "label": "Gamma"},
        {"id": "d", "label": "Delta"},
    ],
    "edges": [
        {"src": "a", "rel": "link", "dst": "b", "weight": 1.0},
        {"src": "c", "rel": "link", "dst": "d", "weight": 1.0},
    ],
}

V2 = {
    "nodes": [
        {"id": "a", "label": "Alpha v2"},
        {"id": "b", "label": "Beta"},
        {"id": "c", "label": "Gamma"},
        {"id": "e", "label": "Epsilon"},
    ],
    "edges": [
        {"src": "a", "rel": "link", "dst": "b", "weight": 2.0},
        {"src": "b", "rel": "link", "dst": "c", "weight": 1.0},
    ],
}


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-memory-graph-diff"
    assert manifest["slug"] == "memory-graph-diff"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_diff_graphs_nodes_edges_orphans() -> None:
    d = mod.diff_graphs(V1, V2)
    assert [n["id"] for n in d["added_nodes"]] == ["e"]
    assert [n["id"] for n in d["removed_nodes"]] == ["d"]
    assert d["renamed_nodes"][0]["id"] == "a"
    assert len(d["reweighted_edges"]) == 1
    assert d["new_orphans"] == ["e"]


def test_detect_merges_and_splits() -> None:
    ms_merge = mod.detect_merges_splits(V1, V2)
    assert ms_merge["merge_count"] == 1

    split_after = {"nodes": V1["nodes"], "edges": []}
    ms_split = mod.detect_merges_splits(V1, split_after)
    assert ms_split["split_count"] == 2


def test_generate_and_apply_patch_round_trip() -> None:
    patch = mod.generate_patch(V1, V2)
    assert patch["op_count"] > 0
    applied = mod.apply_patch(V1, patch["operations"])
    re_diff = mod.diff_graphs(applied["graph"], V2)
    assert re_diff["added_nodes"] == []
    assert re_diff["removed_nodes"] == []
    assert re_diff["renamed_nodes"] == []
    assert re_diff["added_edges"] == []
    assert re_diff["removed_edges"] == []
    assert re_diff["reweighted_edges"] == []


def test_summarize_churn_risk() -> None:
    st = mod.summarize_churn(V1, V2)
    assert st["breaking_changes"] >= 3
    assert st["risk_level"] == "high"
    assert st["merge_count"] == 1


def test_identical_snapshots_low_risk() -> None:
    st = mod.summarize_churn(V1, V1)
    assert st["breaking_changes"] == 0
    assert st["risk_level"] == "low"


def test_validation_errors() -> None:
    assert mod.handle_tool("apply_patch", {"graph": V1, "operations": [{"op": "drop"}]})["ok"] is False
    assert mod.handle_tool("apply_patch", {"graph": V1, "operations": [{"op": "update_node", "id": "missing"}]})["ok"] is False


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = {"before": V1, "after": V2}
    assert mod.main(["--tool", "summarize_churn", "--args", json.dumps(payload)]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["risk_level"] == "high"
