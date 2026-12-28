"""Tests for memory-compactor plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import memory_compactor as mod

ENTRIES = [
    {"id": "m1", "slot": "tz", "text": "Preferred timezone is UTC", "timestamp": "2026-01-01", "tokens": 6},
    {"id": "m2", "slot": "tz", "text": "Preferred timezone is UTC+8", "timestamp": "2026-06-01", "tokens": 7},
    {"id": "m3", "text": "Use strict JSON output for tools", "importance": 0.8, "tokens": 8},
    {"id": "m4", "text": "Use strict JSON output for tools always", "importance": 0.6, "tokens": 9},
    {"id": "m5", "text": "Never break public API contracts", "pinned": True, "tokens": 8},
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert len(manifest) == 14
    assert manifest["id"] == mod.PLUGIN_ID == "superai-memory-compactor"
    assert manifest["slug"] == "memory-compactor"
    assert manifest["category"] == "记忆"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_compact_ledger_merges_and_pins() -> None:
    res = mod.compact_ledger(ENTRIES, dedupe_threshold=0.7)
    assert "m1" in res["superseded_ids"]
    assert "m4" in res["collapsed_duplicate_ids"]
    kept_ids = {e["id"] for e in res["compacted"]}
    assert {"m2", "m3", "m5"}.issubset(kept_ids)
    assert res["compression_ratio"] < 1.0


def test_compact_ledger_budget_preserves_pin() -> None:
    res = mod.compact_ledger(ENTRIES, token_budget=10, dedupe_threshold=0.7)
    kept_ids = {e["id"] for e in res["compacted"]}
    assert "m5" in kept_ids
    assert len(res["budget_dropped_ids"]) >= 1


def test_verify_retention() -> None:
    comp = mod.compact_ledger(ENTRIES, dedupe_threshold=0.7)["compacted"]
    ver = mod.verify_retention(comp, ["UTC+8", "strict JSON output", "missing quantum fact"])
    assert ver["retained_count"] == 2
    assert ver["missing_count"] == 1
    assert ver["lossless"] is False


def test_find_redundancy() -> None:
    red = mod.find_redundancy(ENTRIES, dedupe_threshold=0.7)
    assert red["superseded_ids"] == ["m1"]
    assert len(red["duplicate_pairs"]) == 1


def test_preview_budget_and_render() -> None:
    pv = mod.preview_budget(ENTRIES, budgets=[10, 40])
    assert len(pv["options"]) == 2
    assert pv["options"][1]["compacted_count"] >= pv["options"][0]["compacted_count"]

    rnd = mod.render_compacted(ENTRIES, token_budget=40, include_ids=True)
    assert "[PIN]" in rnd["text"]


def test_validation_errors() -> None:
    assert mod.handle_tool("compact_ledger", {"entries": ENTRIES, "token_budget": 0})["ok"] is False
    assert mod.handle_tool("verify_retention", {"compacted": [], "key_facts": []})["ok"] is False


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = {"entries": ENTRIES}
    assert mod.main(["--tool", "compact_ledger", "--args", json.dumps(payload)]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["compacted_count"] == 3
