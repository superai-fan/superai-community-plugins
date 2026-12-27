"""Tests for chat-decision-log plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import chat_decision_log as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-chat-decision-log"
    assert manifest["slug"] == "chat-decision-log"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_extract_decision_records_bilingual() -> None:
    tx = (
        "[2026-05-01] Alice: Decided to use JSONL instead of XML because it streams cleanly.\n"
        "[2026-05-02] 张三: 确认采用灰度发布方案，因为可以降低故障影响范围。\n"
        "[2026-05-02] Bob: Good morning team.\n"
    )
    res = mod.extract_decision_records(tx)
    assert res["decision_count"] == 2
    d1 = res["decisions"][0]
    assert d1["owner"] == "Alice"
    assert d1["date"] == "2026-05-01"
    assert "streams cleanly" in d1["rationale"]
    assert "XML" in d1["alternatives"]


def test_build_supersession_ledger_explicit_and_implicit() -> None:
    decisions = [
        {"id": "DEC-001", "text": "Decided to enable weekly backups.", "date": "2026-05-01", "owner": "Alice"},
        {"id": "DEC-002", "text": "Decided to use REST for billing.", "date": "2026-05-02", "owner": "Bob"},
        {"id": "DEC-003", "text": "Reversing weekly backups; use daily backups.", "date": "2026-05-10", "owner": "Alice", "reversal_hint": True},
        {"id": "DEC-004", "text": "Switch billing to gRPC.", "date": "2026-05-11", "owner": "Bob", "supersedes": "DEC-002"},
    ]
    ledger = mod.build_supersession_ledger(decisions, similarity_threshold=0.35)
    assert ledger["active_count"] == 2
    assert ledger["superseded_count"] == 2
    assert len(ledger["supersession_links"]) == 2
    by_id = {d["id"]: d for d in ledger["decisions"]}
    assert by_id["DEC-001"]["superseded_by"] == "DEC-003"
    assert by_id["DEC-002"]["superseded_by"] == "DEC-004"


def test_query_active_decisions() -> None:
    ledger = mod.build_supersession_ledger([
        {"id": "DEC-001", "text": "Enable weekly backups.", "owner": "Alice"},
        {"id": "DEC-002", "text": "Disable weekly backups.", "owner": "Alice", "supersedes": "DEC-001"},
        {"id": "DEC-003", "text": "Adopt JSONL log format.", "owner": "Bob"},
    ])
    res = mod.query_active_decisions(ledger, keyword="jsonl", owner="Bob")
    assert res["match_count"] == 1
    assert res["decisions"][0]["id"] == "DEC-003"


def test_detect_decision_conflicts() -> None:
    ledger = mod.build_supersession_ledger([
        {"id": "DEC-001", "text": "Enable public signup beta flag.", "owner": "Alice"},
        {"id": "DEC-002", "text": "Disable public signup beta flag.", "owner": "Bob"},
    ])
    conf = mod.detect_decision_conflicts(ledger, similarity_threshold=0.45)
    assert conf["conflict_count"] == 1
    assert conf["conflicts"][0]["decision_a"] == "DEC-001"
    assert conf["conflicts"][0]["decision_b"] == "DEC-002"


def test_export_decision_log_markdown_and_json() -> None:
    ledger = mod.build_supersession_ledger([
        {"id": "DEC-001", "text": "Adopt v2 schema.", "date": "2026-05-01", "owner": "Alice", "rationale": "simpler versioning"},
    ])
    md = mod.export_decision_log(ledger, fmt="markdown", title="Architecture Rulings")
    assert "# Architecture Rulings" in md["rendered"]
    assert "| DEC-001 | `active` |" in md["rendered"]

    js = mod.export_decision_log(ledger, fmt="json")
    assert json.loads(js["rendered"])["active_count"] == 1


def test_edge_cases_and_error_handling() -> None:
    assert mod.handle_tool("extract_decision_records", {"transcript": "  "})["ok"] is False
    assert mod.handle_tool("build_supersession_ledger", {"decisions": []})["ok"] is False
    assert mod.handle_tool("export_decision_log", {"ledger": {}, "fmt": "xml"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = mod.main([
        "--tool", "extract_decision_records",
        "--args", json.dumps({"transcript": "Lead: Decided to ship on Friday."}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["decision_count"] == 1
