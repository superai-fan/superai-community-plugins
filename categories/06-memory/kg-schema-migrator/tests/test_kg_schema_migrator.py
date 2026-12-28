"""Tests for kg-schema-migrator plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import kg_schema_migrator as mod

TRIPLES = [
    {"s": "alice", "p": "city", "o": "Tokyo"},
    {"s": "alice", "p": "coords", "o": "35.6,139.6"},
    {"s": "bob", "p": "town", "o": "Osaka"},
    {"s": "bob", "p": "temp_note", "o": "old"},
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-kg-schema-migrator"
    assert manifest["slug"] == "kg-schema-migrator"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_apply_migration_merge_split_drop_backfill() -> None:
    steps = [
        {"op": "merge_predicates", "sources": ["city", "town"], "target": "lives_in"},
        {"op": "split_predicate", "from": "coords", "targets": ["lat", "lon"], "delimiter": ","},
        {"op": "drop_predicate", "predicate": "temp_note"},
        {"op": "backfill_default", "predicate": "status", "default_value": "active"},
    ]
    res = mod.apply_migration(TRIPLES, steps)
    preds = {t["p"] for t in res["triples"]}
    assert {"lives_in", "lat", "lon", "status"}.issubset(preds)
    assert "temp_note" not in preds
    assert "city" not in preds


def test_roundtrip_check_is_lossless() -> None:
    steps = [
        {"op": "rename_predicate", "from": "city", "to": "lives_in"},
        {"op": "rename_entity", "from": "alice", "to": "alice_chen"},
        {"op": "split_predicate", "from": "coords", "targets": ["lat", "lon"], "delimiter": ","},
        {"op": "drop_predicate", "predicate": "temp_note"},
        {"op": "backfill_default", "predicate": "active", "default_value": "true"},
    ]
    chk = mod.roundtrip_check(TRIPLES, steps)
    assert chk["lossless"] is True


def test_plan_rollback_and_preview_impact() -> None:
    steps = [{"op": "rename_predicate", "from": "city", "to": "lives_in"}]
    rb = mod.plan_rollback(TRIPLES, steps)
    assert rb["rollback_op_count"] == 1

    pv = mod.preview_impact(TRIPLES, steps)
    assert pv["unique_added"] == 1
    assert pv["unique_removed"] == 1


def test_verify_constraints() -> None:
    res = mod.verify_constraints(
        [{"s": "alice", "p": "lives_in", "o": "Tokyo"}, {"s": "alice", "p": "lives_in", "o": "Osaka"}],
        {"allowed_predicates": ["lives_in"], "required_predicates": ["status"], "max_cardinality": {"lives_in": 1}},
    )
    assert res["valid"] is False
    kinds = {v["kind"] for v in res["violations"]}
    assert kinds == {"missing_required_predicate", "max_cardinality_exceeded"}


def test_rename_entity_updates_subject_and_object() -> None:
    res = mod.apply_migration(
        [{"s": "a", "p": "knows", "o": "b"}, {"s": "b", "p": "knows", "o": "a"}],
        [{"op": "rename_entity", "from": "a", "to": "alpha"}],
    )
    assert {"s": "alpha", "p": "knows", "o": "b"} in res["triples"]
    assert {"s": "b", "p": "knows", "o": "alpha"} in res["triples"]


def test_validation_errors() -> None:
    assert mod.handle_tool("apply_migration", {"triples": TRIPLES, "steps": [{"op": "nope"}]})["ok"] is False
    assert mod.handle_tool("verify_constraints", {"triples": [["a", "p", ""]], "constraints": {}})["ok"] is False


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = {"triples": TRIPLES, "steps": [{"op": "rename_predicate", "from": "city", "to": "lives_in"}]}
    assert mod.main(["--tool", "preview_impact", "--args", json.dumps(payload)]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["unique_added"] == 1
