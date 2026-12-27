"""Unit tests for agent-memory-dedup plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_simhash,
    detect_conflicts,
    find_duplicates,
    handle_tool_call,
    merge_memories,
)
from src.agent_memory_dedup import main


def _memories() -> list[dict]:
    return [
        {"id": "m1", "text": "User prefers concise bilingual status summaries", "timestamp": 100, "confidence": 0.7, "tags": ["style"]},
        {"id": "m2", "text": "User prefers concise bilingual status summaries daily", "timestamp": 200, "confidence": 0.9, "tags": ["prefs"]},
        {"id": "m3", "text": "Team release window happens every Friday afternoon", "timestamp": 150, "confidence": 0.8, "tags": ["ops"]},
    ]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-agent-memory-dedup"
    assert {t["name"] for t in TOOL_SPEC} == {
        "compute_simhash",
        "find_duplicates",
        "merge_memories",
        "detect_conflicts",
    }


def test_compute_simhash_is_deterministic():
    res1 = compute_simhash(["User prefers dark mode"])
    res2 = compute_simhash(["User prefers dark mode"])
    assert res1["fingerprints"][0]["simhash_hex"] == res2["fingerprints"][0]["simhash_hex"]


def test_find_duplicates_matches_near_dups():
    res = find_duplicates(_memories(), jaccard_threshold=0.6, max_hamming_distance=10)
    assert res["duplicate_pair_count"] == 1
    assert {res["pairs"][0]["id_a"], res["pairs"][0]["id_b"]} == {"m1", "m2"}


def test_merge_memories_preserves_provenance():
    res = merge_memories(_memories(), jaccard_threshold=0.6, resolution_strategy="newest")
    assert res["output_count"] == 2
    assert res["merged_cluster_count"] == 1
    merged = next(m for m in res["memories"] if m["merge_count"] == 2)
    assert set(merged["source_ids"]) == {"m1", "m2"}
    assert merged["superseded_ids"] == ["m1"]
    assert set(merged["tags"]) == {"style", "prefs"}


def test_detect_conflicts_fact_key_and_polarity():
    mems = [
        {"id": "a", "fact_key": "theme", "value": "dark", "text": "User prefers dark theme mode", "timestamp": 10},
        {"id": "b", "fact_key": "theme", "value": "light", "text": "User prefers not dark theme mode", "timestamp": 20},
    ]
    res = detect_conflicts(mems, resolution_strategy="newest")
    kinds = {c["kind"] for c in res["conflicts"]}
    assert "fact_key_mismatch" in kinds
    assert "polarity_contradiction" in kinds
    assert all(c["recommended_winner_id"] == "b" for c in res["conflicts"])


def test_merge_strategy_highest_confidence():
    mems = [
        {"id": "x1", "text": "Prefer short summary", "timestamp": 100, "confidence": 0.99},
        {"id": "x2", "text": "Prefer short summary text", "timestamp": 200, "confidence": 0.4},
    ]
    res = merge_memories(mems, jaccard_threshold=0.6, resolution_strategy="highest_confidence")
    assert res["memories"][0]["superseded_ids"] == ["x2"]


def test_handle_tool_call_and_errors():
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    with pytest.raises(ValueError, match="non-empty"):
        compute_simhash([])
    res = handle_tool_call("find_duplicates", {"memories": _memories()})
    assert res["memory_count"] == 3


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"texts": ["hello world"]})
    assert main(["--tool", "compute_simhash", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["count"] == 1
