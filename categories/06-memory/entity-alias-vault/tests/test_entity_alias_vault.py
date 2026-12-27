"""Tests for entity-alias-vault plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import entity_alias_vault as mod


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-entity-alias-vault"
    assert manifest["slug"] == "entity-alias-vault"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_score_similarity_honorifics_and_metrics() -> None:
    exact = mod.score_similarity("Dr. Alice Chen", "alice chen")
    assert exact["exact_match"] is True
    assert exact["hybrid_score"] == 1.0

    fuzzy = mod.score_similarity("PostgreSQL", "Postgres SQL")
    assert 0.65 < fuzzy["jaro_winkler"] <= 1.0
    assert fuzzy["levenshtein_distance"] == 2
    assert fuzzy["hybrid_score"] > 0.6


def test_cluster_entities_deterministic_and_grouped() -> None:
    entities = [
        {"name": "Acme Corp", "type": "org"},
        {"name": "ACME Inc.", "type": "org"},
        {"name": "Beta Labs", "type": "org"},
        {"name": "Acme", "type": "product"},
    ]
    res1 = mod.cluster_entities(entities, threshold=0.85, require_same_type=True)
    res2 = mod.cluster_entities(entities, threshold=0.85, require_same_type=True)
    assert res1["cluster_count"] == 3
    assert res1["merged_mentions"] == 1
    assert [c["canonical_id"] for c in res1["clusters"]] == [c["canonical_id"] for c in res2["clusters"]]


def test_cluster_entities_cjk() -> None:
    entities = [
        {"name": "记忆检索系统", "type": "module"},
        {"name": "记忆检索模块", "type": "module"},
        {"name": "支付网关", "type": "module"},
    ]
    res = mod.cluster_entities(entities, threshold=0.6)
    assert res["cluster_count"] == 2


def test_detect_collisions_alias_and_near_dup() -> None:
    clusters = [
        {"canonical_id": "ent-1", "canonical_name": "Alpha", "type": "org", "aliases": ["A1", "shared"]},
        {"canonical_id": "ent-2", "canonical_name": "Alphaa", "type": "project", "aliases": ["shared"]},
    ]
    col = mod.detect_collisions(clusters, near_duplicate_threshold=0.8)
    assert col["alias_collision_count"] == 1
    assert col["alias_collisions"][0]["cross_type"] is True
    assert col["near_duplicate_count"] == 1


def test_apply_operations_merge_and_split() -> None:
    clusters = [
        {"canonical_id": "ent-a", "canonical_name": "OpenAI API", "type": "service", "aliases": ["OA"], "member_count": 1},
        {"canonical_id": "ent-b", "canonical_name": "OpenAI Gateway", "type": "service", "aliases": ["OAG"], "member_count": 1},
    ]
    merged = mod.apply_operations(
        clusters,
        [{"op": "merge", "source_ids": ["ent-a", "ent-b"], "target_id": "ent-a", "canonical_name": "OpenAI API"}],
    )
    assert merged["cluster_count"] == 1
    assert "OAG" in merged["clusters"][0]["aliases"]
    assert merged["clusters"][0]["member_count"] == 2

    split = mod.apply_operations(
        merged["clusters"],
        [{"op": "split", "source_id": "ent-a", "new_canonical_name": "OpenAI Gateway", "move_aliases": ["OAG"]}],
    )
    assert split["cluster_count"] == 2
    assert split["audit"][0]["op"] == "split"


def test_export_lookup_index() -> None:
    clusters = [
        {"canonical_id": "ent-1", "canonical_name": "Dr. Alice", "aliases": ["Alice A"]},
        {"canonical_id": "ent-2", "canonical_name": "Bob", "aliases": ["alice a"]},
    ]
    idx = mod.export_lookup_index(clusters)
    assert idx["entity_count"] == 2
    assert idx["alias_to_id"]["alice"] == "ent-1"
    assert idx["collision_count"] == 1


def test_jaro_winkler_and_levenshtein_edges() -> None:
    assert mod.levenshtein_distance("", "abc") == 3
    assert mod.levenshtein_distance("abc", "abc") == 0
    assert mod.jaro_winkler("", "abc") == 0.0
    assert mod.jaro_winkler("abc", "abc") == 1.0


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("cluster_entities", {"entities": [], "threshold": 2.0})["ok"] is False
    assert mod.handle_tool("apply_operations", {"clusters": [], "operations": [{"op": "drop"}]})["ok"] is False
    assert mod.handle_tool("apply_operations", {"clusters": [], "operations": [{"op": "merge", "source_ids": ["a"]}]})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = {"left": "SuperAI Hub", "right": "superai hub"}
    assert mod.main(["--tool", "score_similarity", "--args", json.dumps(payload)]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["exact_match"] is True
