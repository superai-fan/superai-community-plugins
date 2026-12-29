"""Tests for redline-clause-diff plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import redline_clause_diff as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-redline-clause-diff"
    assert manifest["slug"] == "redline-clause-diff"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_compute_word_redline() -> None:
    diff = mod.compute_word_redline("Payment due in 30 days.", "Payment due in 45 days net.")
    assert diff["changed"] is True
    assert "[-30 days.-]" in diff["redline"]
    assert "{+45 days net.+}" in diff["redline"]


def test_track_clause_negotiation_accept_and_reject() -> None:
    base = {"1.1": "Liability capped at 6 months.", "2.1": "Payment due in 30 days."}
    events = [
        {"clause_id": "1.1", "author": "Legal", "action": "propose", "text": "Liability capped at 12 months."},
        {"clause_id": "1.1", "author": "Vendor", "action": "accept"},
        {"clause_id": "2.1", "author": "Buyer", "action": "propose", "text": "Payment due in 90 days."},
        {"clause_id": "2.1", "author": "Finance", "action": "reject"},
    ]
    tracked = mod.track_clause_negotiation(base, events)
    assert tracked["ready_to_sign"] is True
    assert tracked["clauses"]["1.1"]["status"] == "accepted"
    assert tracked["clauses"]["1.1"]["current_text"] == "Liability capped at 12 months."
    assert tracked["clauses"]["2.1"]["status"] == "rejected"


def test_detect_clause_conflicts_competing_authors() -> None:
    tracked = mod.track_clause_negotiation(
        {"3.1": "Notice period is 30 days."},
        [
            {"clause_id": "3.1", "author": "Alice", "action": "propose", "text": "Notice period is 15 days."},
            {"clause_id": "3.1", "author": "Bob", "action": "propose", "text": "Notice period is 60 days."},
        ],
    )
    assert tracked["ready_to_sign"] is False
    conf = mod.detect_clause_conflicts(tracked)
    assert conf["conflict_count"] == 1
    assert conf["conflicts"][0]["authors"] == ["Alice", "Bob"]


def test_assemble_clean_clauses() -> None:
    tracked = mod.track_clause_negotiation(
        {"1": "Original A.", "2": "Original B."},
        [
            {"clause_id": "1", "author": "A", "action": "propose", "text": "Updated A."},
            {"clause_id": "1", "author": "B", "action": "accept"},
        ],
    )
    clean = mod.assemble_clean_clauses(tracked)
    assert clean["clean_to_finalize"] is True
    assert clean["clauses"]["1"] == "Updated A."
    assert clean["clauses"]["2"] == "Original B."


def test_render_redline_markdown_and_json() -> None:
    tracked = mod.track_clause_negotiation(
        {"1.1": "Uptime target is 99.5%."},
        [
            {"clause_id": "1.1", "author": "Ops", "action": "propose", "text": "Uptime target is 99.9%."},
            {"clause_id": "1.1", "author": "Lead", "action": "accept"},
        ],
    )
    md = mod.render_redline_markdown(tracked, fmt="markdown", title="SLA Redline")
    assert "# SLA Redline" in md["rendered"]
    assert "[-99.5%.-]" in md["rendered"]
    assert "{+99.9%.+}" in md["rendered"]

    js = mod.render_redline_markdown(tracked, fmt="json")
    assert json.loads(js["rendered"])["ready_to_sign"] is True


def test_edge_cases_and_error_handling() -> None:
    assert mod.handle_tool("track_clause_negotiation", {"base_clauses": {}, "events": []})["ok"] is False
    assert mod.handle_tool("track_clause_negotiation", {"base_clauses": {"1": "a"}, "events": [{"clause_id": "1", "action": "destroy"}]})["ok"] is False
    assert mod.handle_tool("render_redline_markdown", {"tracked": {}, "fmt": "docx"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = mod.main([
        "--tool", "compute_word_redline",
        "--args", json.dumps({"before": "Net 30", "after": "Net 45"}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert "[-30-]" in out["result"]["redline"]
