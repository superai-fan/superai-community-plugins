"""Tests for memory-audit-trail plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import memory_audit_trail as mod

EVENTS = [
    {"action": "insert", "key": "tz", "value": "UTC", "actor": "alice", "reason": "init", "timestamp": "2026-12-01T10:00:00Z"},
    {"action": "update", "key": "tz", "value": "UTC+8", "actor": "alice", "reason": "move", "timestamp": "2026-12-01T10:05:00Z"},
    {"action": "pin", "key": "tz", "actor": "alice", "reason": "lock", "timestamp": "2026-12-01T10:10:00Z"},
    {"action": "insert", "key": "temp", "value": "123", "actor": "bot", "reason": "scratch", "timestamp": "2026-12-02T10:00:00Z"},
    {"action": "delete", "key": "temp", "actor": "bot", "reason": "cleanup", "timestamp": "2026-12-02T10:05:00Z"},
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-memory-audit-trail"
    assert manifest["slug"] == "memory-audit-trail"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_append_and_verify_chain() -> None:
    res = mod.append_events(EVENTS)
    assert res["total_entries"] == 5
    chk = mod.verify_chain(res["ledger"])
    assert chk["valid"] is True
    assert chk["head_hash"] == res["head_hash"]


def test_verify_chain_detects_tampering() -> None:
    ledger = mod.append_events(EVENTS)["ledger"]
    ledger[1]["value"] = "UTC-5"
    chk = mod.verify_chain(ledger)
    assert chk["valid"] is False
    assert chk["first_bad_seq"] == 2


def test_reconstruct_state_by_seq_and_time() -> None:
    ledger = mod.append_events(EVENTS)["ledger"]
    early = mod.reconstruct_state(ledger, at_seq=1)
    assert early["state"] == {"tz": "UTC"}

    mid = mod.reconstruct_state(ledger, at_timestamp="2026-12-02T10:01:00Z")
    assert mid["state"] == {"temp": "123", "tz": "UTC+8"}
    assert mid["pinned_keys"] == ["tz"]

    final = mod.reconstruct_state(ledger)
    assert final["state"] == {"tz": "UTC+8"}


def test_detect_churn_bursts() -> None:
    ledger = mod.append_events(EVENTS)["ledger"]
    churn = mod.detect_churn(ledger, window_minutes=20.0, burst_threshold=3)
    assert churn["key_burst_count"] == 1
    assert churn["key_bursts"][0]["key"] == "tz"
    assert churn["actor_bursts"][0]["actor"] == "alice"


def test_summarize_ledger() -> None:
    ledger = mod.append_events(EVENTS)["ledger"]
    sm = mod.summarize_ledger(ledger)
    assert sm["chain_valid"] is True
    assert sm["active_key_count"] == 1
    assert sm["pinned_key_count"] == 1


def test_validation_errors() -> None:
    assert mod.handle_tool("append_events", {"events": [{"action": "drop", "key": "x"}]})["ok"] is False
    assert mod.handle_tool("detect_churn", {"ledger": [], "burst_threshold": 1})["ok"] is False


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = {"events": EVENTS[:2]}
    assert mod.main(["--tool", "append_events", "--args", json.dumps(payload)]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["total_entries"] == 2
