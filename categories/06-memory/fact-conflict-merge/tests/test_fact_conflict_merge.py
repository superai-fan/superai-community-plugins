"""Tests for fact-conflict-merge plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import fact_conflict_merge as mod


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-fact-conflict-merge"
    assert manifest["slug"] == "fact-conflict-merge"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"] == "https://superai.fan/plugins/fact-conflict-merge"
    assert manifest["zero_trust_verified"] is True


def test_normalize_facts_aliases_and_clamping() -> None:
    raw = [
        {"id": "f1", "subject": "  Dr. Alice ", "predicate": "Lives In", "object": "NOT Paris", "confidence": 1.4},
    ]
    out = mod.normalize_facts(
        raw,
        subject_aliases={"dr. alice": "alice"},
        predicate_aliases={"lives_in": "city"},
    )
    assert out["count"] == 1
    fact = out["facts"][0]
    assert fact["subject_key"] == "alice"
    assert fact["predicate_key"] == "city"
    assert fact["negated"] is True
    assert fact["object_base_key"] == "paris"
    assert fact["confidence"] == 1.0
    assert len(out["warnings"]) == 1


def test_detect_all_four_conflict_types() -> None:
    facts = [
        {"id": "d1", "subject": "Alice", "predicate": "role", "object": "Engineer", "source": "s1"},
        {"id": "d2", "subject": "a.", "predicate": "job_title", "object": "engineer", "source": "s2"},
        {"id": "c1", "subject": "Bob", "predicate": "city", "object": "Berlin"},
        {"id": "c2", "subject": "Bob", "predicate": "city", "object": "Munich"},
        {"id": "t1", "subject": "Carol", "predicate": "timezone", "object": "UTC", "timestamp": "2026-01-01T00:00:00Z"},
        {"id": "t2", "subject": "Carol", "predicate": "timezone", "object": "UTC+9", "timestamp": "2026-06-01T00:00:00Z"},
        {"id": "e1", "subject": "Dave", "predicate": "prefers", "object": "dark mode"},
        {"id": "e2", "subject": "Dave", "predicate": "dislikes", "object": "dark mode"},
    ]
    res = mod.detect_conflicts(
        facts,
        subject_aliases={"a.": "alice"},
        predicate_aliases={"job_title": "role"},
    )
    counts = res["counts_by_type"]
    assert counts["duplicate_alias"] == 1
    assert counts["direct_value_conflict"] == 1
    assert counts["temporal_supersession"] == 1
    assert counts["mutually_exclusive_predicate"] == 1


def test_merge_latest_wins_and_highest_confidence() -> None:
    facts = [
        {"id": "f1", "subject": "Alice", "predicate": "timezone", "object": "UTC", "confidence": 0.95, "timestamp": "2026-01-01T00:00:00Z", "source": "import"},
        {"id": "f2", "subject": "Alice", "predicate": "timezone", "object": "UTC+8", "confidence": 0.70, "timestamp": "2026-09-01T00:00:00Z", "source": "manual"},
    ]
    latest = mod.merge_facts(facts, strategy="latest_wins")
    assert latest["canonical_facts"][0]["id"] == "f2"
    assert latest["audit_trail"][0]["discarded_fact_ids"] == ["f1"]

    conf = mod.merge_facts(facts, strategy="highest_confidence")
    assert conf["canonical_facts"][0]["id"] == "f1"


def test_merge_source_priority_and_flag_for_review() -> None:
    facts = [
        {"id": "f1", "subject": "App", "predicate": "primary_model", "object": "alpha", "source": "wiki", "confidence": 0.9},
        {"id": "f2", "subject": "App", "predicate": "primary_model", "object": "beta", "source": "policy", "confidence": 0.6},
    ]
    prio = mod.merge_facts(facts, strategy="source_priority", source_priority=["policy", "wiki"])
    assert prio["canonical_facts"][0]["id"] == "f2"

    flagged = mod.merge_facts(facts, strategy="flag_for_review")
    assert flagged["canonical_count"] == 0
    assert flagged["review_count"] == 1
    assert flagged["audit_trail"][0]["action"] == "flagged_for_review"


def test_negation_conflict_detected() -> None:
    facts = [
        {"id": "n1", "subject": "Team", "predicate": "uses", "object": "GraphQL"},
        {"id": "n2", "subject": "Team", "predicate": "uses", "object": "not GraphQL"},
    ]
    res = mod.detect_conflicts(facts)
    assert res["conflict_count"] == 1
    assert res["conflicts"][0]["type"] == "direct_value_conflict"


def test_diff_fact_sets_classification() -> None:
    base = [
        {"id": "1", "subject": "Alice", "predicate": "city", "object": "Tokyo", "timestamp": "2026-01-01T00:00:00Z"},
        {"id": "2", "subject": "Alice", "predicate": "theme", "object": "dark"},
        {"id": "3", "subject": "Alice", "predicate": "role", "object": "lead"},
    ]
    incoming = [
        {"id": "10", "subject": "Alice", "predicate": "theme", "object": "dark"},
        {"id": "11", "subject": "Alice", "predicate": "city", "object": "Osaka", "timestamp": "2026-10-01T00:00:00Z"},
        {"id": "12", "subject": "Alice", "predicate": "role", "object": "architect"},
        {"id": "13", "subject": "Alice", "predicate": "likes", "object": "rust"},
    ]
    diff = mod.diff_fact_sets(base, incoming)
    assert diff["unchanged_count"] == 1
    assert diff["superseded_count"] == 1
    assert diff["conflicting_count"] == 1
    assert diff["added_count"] == 1


def test_summarize_audit_stats() -> None:
    facts = [
        {"id": "a1", "subject": "U1", "predicate": "city", "object": "A", "source": "s1", "timestamp": "2026-01-01T00:00:00Z"},
        {"id": "a2", "subject": "U1", "predicate": "city", "object": "B", "source": "s2", "timestamp": "2026-02-01T00:00:00Z"},
        {"id": "b1", "subject": "U2", "predicate": "role", "object": "dev", "source": "s2"},
        {"id": "b2", "subject": "u2", "predicate": "role", "object": "Dev", "source": "s1"},
    ]
    merged = mod.merge_facts(facts, strategy="latest_wins")
    summary = mod.summarize_audit(merged["audit_trail"])
    assert summary["total_events"] == 2
    assert summary["discarded_facts"] == 2
    assert summary["counts_by_action"]["resolved"] == 1
    assert summary["counts_by_action"]["deduplicated"] == 1


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("merge_facts", {"facts": [], "strategy": "coin_flip"})["ok"] is False
    assert mod.handle_tool("normalize_facts", {"facts": [{"subject": "A", "predicate": "p", "object": ""}]})["ok"] is False
    assert mod.handle_tool("normalize_facts", {"facts": [{"id": "x", "subject": "A", "predicate": "p", "object": "v"}, {"id": "x", "subject": "B", "predicate": "p", "object": "v"}]})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = {"facts": [{"subject": "A", "predicate": "city", "object": "X"}, {"subject": "A", "predicate": "city", "object": "Y"}]}
    assert mod.main(["--tool", "detect_conflicts", "--args", json.dumps(payload)]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["conflict_count"] == 1
