"""Tests for inverted-idx-lab plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import inverted_idx_lab as mod

DOCS = [
    {"id": "d1", "text": "positional inverted index enables exact phrase search"},
    {"id": "d2", "text": "inverted index compression uses delta gap encoding"},
    {"id": "d3", "text": "graph traversal uses shortest path search"},
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-inverted-idx-lab"
    assert manifest["slug"] == "inverted-idx-lab"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_boolean_search_ops() -> None:
    res = mod.boolean_search(DOCS, "(inverted AND search) AND NOT delta")
    assert res["matched_ids"] == ["d1"]

    res2 = mod.boolean_search(DOCS, '"exact phrase" OR graph')
    assert set(res2["matched_ids"]) == {"d1", "d3"}


def test_phrase_search_positions() -> None:
    res = mod.phrase_search(DOCS, "inverted index")
    assert res["match_count"] == 2
    assert res["results"][0]["positions"] == [1]


def test_proximity_search_ordered_and_unordered() -> None:
    unord = mod.proximity_search(DOCS, "enables", "positional", max_distance=4, ordered=False)
    assert unord["match_count"] == 1
    assert unord["results"][0]["id"] == "d1"

    ord_miss = mod.proximity_search(DOCS, "enables", "positional", max_distance=4, ordered=True)
    assert ord_miss["match_count"] == 0


def test_posting_stats_compression() -> None:
    st = mod.posting_stats(DOCS, top_k=5)
    assert st["doc_count"] == 3
    assert st["delta_gap_varint_bytes"] < st["raw_posting_bytes"]
    assert st["savings_ratio"] > 0.5


def test_explain_boolean() -> None:
    exp = mod.explain_boolean(DOCS, "inverted AND phrase", "d1")
    assert exp["matched"] is True
    assert exp["score"] > 0
    assert len(exp["term_breakdown"]) == 2


def test_validation_errors() -> None:
    assert mod.handle_tool("boolean_search", {"documents": DOCS, "query": "(inverted"})["ok"] is False
    assert mod.handle_tool("proximity_search", {"documents": DOCS, "term_a": "a", "term_b": "b", "max_distance": 0})["ok"] is False
    assert mod.handle_tool("explain_boolean", {"documents": DOCS, "query": "inverted", "doc_id": "missing"})["ok"] is False


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = {"documents": DOCS, "phrase": "delta gap"}
    assert mod.main(["--tool", "phrase_search", "--args", json.dumps(payload)]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["match_count"] == 1
