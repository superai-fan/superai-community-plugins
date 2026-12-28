"""Tests for kg-triple-audit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import kg_triple_audit as mod

ENTITIES = {
    "alice": "person",
    "bob": "person",
    "carol": "person",
    "acme": "org",
    "unused": "org",
}

SCHEMA = {
    "predicates": {
        "works_at": {"domain": "person", "range": "org", "max_cardinality": 1, "inverse_of": "employs"},
        "employs": {"domain": "org", "range": "person"},
        "knows": {"domain": "person", "range": "person", "symmetric": True},
        "reports_to": {"domain": "person", "range": "person", "transitive": True},
    }
}


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-kg-triple-audit"
    assert manifest["slug"] == "kg-triple-audit"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_audit_triples_clean_passes() -> None:
    clean = [
        {"subject": "alice", "predicate": "works_at", "object": "acme"},
        {"subject": "acme", "predicate": "employs", "object": "alice"},
        {"subject": "alice", "predicate": "knows", "object": "bob"},
        {"subject": "bob", "predicate": "knows", "object": "alice"},
    ]
    res = mod.audit_triples(clean, entities={k: v for k, v in ENTITIES.items() if k in ("alice", "bob", "acme")}, schema=SCHEMA)
    assert res["score"] == 100
    assert res["verdict"] == "pass"


def test_check_cardinality_violations() -> None:
    triples = [
        ["alice", "works_at", "acme"],
        ["alice", "works_at", "beta"],
    ]
    res = mod.check_cardinality(triples, SCHEMA, entities=ENTITIES)
    assert res["valid"] is False
    assert res["violations"][0]["kind"] == "max_cardinality_exceeded"


def test_check_properties_inverse_sym_trans() -> None:
    triples = [
        ["alice", "works_at", "acme"],
        ["alice", "knows", "bob"],
        ["alice", "reports_to", "bob"],
        ["bob", "reports_to", "carol"],
    ]
    props = mod.check_properties(triples, SCHEMA)
    assert props["inverse_violation_count"] == 1
    assert props["symmetry_violation_count"] == 1
    assert props["transitivity_violation_count"] == 1
    assert len(props["suggested_triples"]) == 3


def test_find_orphans_dangling_and_dups() -> None:
    triples = [
        ["alice", "knows", "ghost"],
        ["alice", "knows", "ghost"],
        ["bob", "knows", "bob"],
    ]
    hyg = mod.find_orphans_dangling(triples, entities=ENTITIES)
    assert hyg["duplicate_count"] == 1
    assert hyg["self_loop_count"] == 1
    assert hyg["dangling_entities"] == ["ghost"]
    assert "unused" in hyg["orphan_nodes"]


def test_domain_range_mismatch_detected() -> None:
    triples = [["acme", "works_at", "alice"]]
    audit = mod.audit_triples(triples, entities=ENTITIES, schema=SCHEMA)
    assert len(audit["type_violations"]) == 2
    assert audit["verdict"] != "pass"


def test_triple_stats_counts() -> None:
    st = mod.triple_stats([["a", "p1", "b"], ["a", "p2", "c"], ["a", "p1", "b"]])
    assert st["triple_count"] == 3
    assert st["unique_triple_count"] == 2
    assert st["unique_entities"] == 3


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("triple_stats", {"triples": [["a", "p", ""]]})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = {"triples": [["alice", "knows", "bob"]]}
    assert mod.main(["--tool", "triple_stats", "--args", json.dumps(payload)]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["triple_count"] == 1
