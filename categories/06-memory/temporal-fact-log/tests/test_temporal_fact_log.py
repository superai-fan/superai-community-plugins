"""Tests for temporal-fact-log plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import temporal_fact_log as mod

LEDGER = [
    {"id": "e1", "subject": "Alice", "predicate": "city", "value": "Tokyo", "valid_from": "2026-01-01", "valid_to": "2026-05-01", "recorded_at": "2026-01-02"},
    {"id": "e2", "subject": "Alice", "predicate": "city", "value": "Osaka", "valid_from": "2026-06-01", "valid_to": "2026-12-31", "recorded_at": "2026-06-01"},
    {"id": "e3", "subject": "Alice", "predicate": "role", "value": "Engineer", "valid_from": "2026-01-01", "recorded_at": "2026-01-01"},
    {"id": "e4", "subject": "Alice", "predicate": "role", "value": "Staff Engineer", "valid_from": "2026-07-01", "recorded_at": "2026-07-01"},
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-temporal-fact-log"
    assert manifest["slug"] == "temporal-fact-log"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_validate_ledger_clean_and_errors() -> None:
    ok = mod.validate_ledger(LEDGER)
    assert ok["valid"] is True
    assert ok["accepted_count"] == 4
    assert ok["unique_slots"] == 2
    assert ok["open_ended_count"] == 2

    bad = mod.validate_ledger([
        {"id": "b1", "subject": "A", "predicate": "p", "value": "v", "valid_from": "2026-05-01", "valid_to": "2026-04-01"},
        {"id": "b2", "subject": "", "predicate": "p", "value": "v", "valid_from": "2026-05-01"},
    ])
    assert bad["valid"] is False
    assert bad["error_count"] == 2


def test_query_as_of_bitemporal() -> None:
    early = mod.query_as_of(LEDGER, valid_as_of="2026-03-01", recorded_as_of="2026-03-01")
    vals = {f["predicate"]: f["value"] for f in early["facts"]}
    assert vals == {"city": "Tokyo", "role": "Engineer"}

    # In August 2026, querying with recorded_as_of=2026-06-15 hides Staff Engineer recorded 2026-07-01
    past_belief = mod.query_as_of(LEDGER, valid_as_of="2026-08-01", recorded_as_of="2026-06-15")
    role_fact = next(f for f in past_belief["facts"] if f["predicate"] == "role")
    assert role_fact["value"] == "Engineer"

    current = mod.query_as_of(LEDGER, valid_as_of="2026-08-01", subject="Alice", predicate="role")
    assert current["facts"][0]["value"] == "Staff Engineer"


def test_detect_anomalies_overlap_and_gap() -> None:
    an = mod.detect_anomalies(LEDGER)
    assert an["gap_count"] == 1
    assert an["gaps"][0]["gap_start"].startswith("2026-05-01")
    assert an["gaps"][0]["gap_end"].startswith("2026-06-01")
    assert an["overlap_count"] == 1
    assert an["overlaps"][0]["entry_ids"] == ["e3", "e4"]


def test_detect_anomalies_same_value_overlap_option() -> None:
    data = [
        {"id": "x1", "subject": "S", "predicate": "p", "value": "same", "valid_from": "2026-01-01", "valid_to": "2026-06-01"},
        {"id": "x2", "subject": "S", "predicate": "p", "value": "same", "valid_from": "2026-04-01", "valid_to": "2026-09-01"},
    ]
    assert mod.detect_anomalies(data, allow_same_value_overlap=False)["overlap_count"] == 1
    assert mod.detect_anomalies(data, allow_same_value_overlap=True)["overlap_count"] == 0


def test_diff_snapshots_added_removed_changed() -> None:
    entries = LEDGER + [
        {"id": "e5", "subject": "Alice", "predicate": "team", "value": "search", "valid_from": "2026-07-01", "recorded_at": "2026-07-01"},
    ]
    diff = mod.diff_snapshots(entries, from_date="2026-03-01", to_date="2026-08-01")
    assert diff["added_count"] == 1
    assert diff["changed_count"] == 2
    assert diff["removed_count"] == 0

    gap_diff = mod.diff_snapshots(entries, from_date="2026-03-01", to_date="2026-05-15")
    assert gap_diff["removed_count"] == 1


def test_slot_timeline_order() -> None:
    tl = mod.slot_timeline(LEDGER, subject="alice", predicate="CITY")
    assert tl["event_count"] == 2
    assert [e["id"] for e in tl["timeline"]] == ["e1", "e2"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("query_as_of", {"entries": LEDGER, "valid_as_of": ""})["ok"] is False
    assert mod.handle_tool("slot_timeline", {"entries": LEDGER, "subject": "", "predicate": "city"})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = {"entries": LEDGER, "valid_as_of": "2026-08-01", "predicate": "city"}
    assert mod.main(["--tool", "query_as_of", "--args", json.dumps(payload)]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["facts"][0]["value"] == "Osaka"
