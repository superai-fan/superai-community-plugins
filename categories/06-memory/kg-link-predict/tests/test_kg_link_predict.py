"""Tests for kg-link-predict plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import kg_link_predict as mod

EDGES = [
    {"src": "a", "dst": "b"},
    {"src": "a", "dst": "c"},
    {"src": "b", "dst": "d"},
    {"src": "c", "dst": "d"},
    {"src": "d", "dst": "e"},
    {"src": "b", "dst": "f"},
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-kg-link-predict"
    assert manifest["slug"] == "kg-link-predict"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_predict_links_ranks_ad_pair() -> None:
    res = mod.predict_links(EDGES, metric="adamic_adar", top_k=5)
    assert res["predictions"][0]["pair"] == ["a", "d"]
    assert res["predictions"][0]["common_count"] == 2


def test_recommend_for_node() -> None:
    rec = mod.recommend_for_node(EDGES, "a", metric="resource_allocation", top_k=3)
    assert rec["recommendations"][0]["node"] == "d"


def test_explain_pair_all_metrics() -> None:
    exp = mod.explain_pair(EDGES, "a", "d")
    assert exp["already_connected"] is False
    assert exp["scores"]["common_neighbors"] == 2.0
    assert exp["scores"]["jaccard"] == 0.66667
    assert len(exp["contributions"]) == 2


def test_compare_metrics_consensus() -> None:
    cmp_res = mod.compare_metrics(EDGES, top_k=3)
    assert ["a", "d"] in cmp_res["consensus_pairs"]


def test_evaluate_holdout_auc() -> None:
    ev = mod.evaluate_holdout(EDGES, [{"src": "a", "dst": "d"}], metric="adamic_adar", k=2)
    assert ev["auc_lite"] == 0.9375
    assert ev["hits_at_k"] == 1.0


def test_validation_errors() -> None:
    assert mod.handle_tool("predict_links", {"edges": EDGES, "metric": "bad"})["ok"] is False
    assert mod.handle_tool("recommend_for_node", {"edges": EDGES, "node": "ghost"})["ok"] is False


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = {"edges": EDGES, "u": "a", "v": "d"}
    assert mod.main(["--tool", "explain_pair", "--args", json.dumps(payload)]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["scores"]["common_neighbors"] == 2.0
