"""Tests for team-handoff-log plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import team_handoff_log as mod


def _entries() -> list[dict]:
    full_checks = {
        "active_incidents_reviewed": True,
        "open_followups_assigned": True,
        "monitoring_verified": True,
        "runbook_links_attached": True,
    }
    return [
        {
            "id": "H1",
            "outgoing": "alice",
            "incoming": "bob",
            "summary": "Calm shift with one DNS alert resolved.",
            "handoff_min": 0,
            "ack_min": 8,
            "severity": "sev2",
            "checklist": full_checks,
            "issues": ["dns-latency", "disk-warn"],
            "open_blockers": 0,
        },
        {
            "id": "H2",
            "outgoing": "bob",
            "incoming": "carol",
            "summary": "Repeated DNS latency alert under investigation.",
            "handoff_min": 480,
            "ack_min": 505,
            "severity": "sev2",
            "checklist": {"active_incidents_reviewed": True},
            "issues": ["dns-latency"],
            "open_blockers": 1,
        },
        {
            "id": "H3",
            "outgoing": "carol",
            "incoming": "carol",
            "summary": "",
            "handoff_min": 960,
            "ack_min": None,
            "severity": "sev1",
            "checklist": {},
            "issues": ["queue-lag"],
            "open_blockers": 3,
        },
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-team-handoff-log"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])


def test_validate_handoff_log() -> None:
    val = mod.validate_handoff_log(_entries())
    assert val["valid_count"] == 1
    assert val["invalid_count"] == 2
    assert "distinct_incoming_owner" in val["entries"][2]["missing_fields"]
    assert "summary" in val["entries"][2]["missing_fields"]


def test_track_ack_sla() -> None:
    rep = mod.track_ack_sla(_entries())
    assert rep["acked_count"] == 2
    assert rep["unacked_count"] == 1
    assert rep["breach_count"] == 2
    assert rep["mean_lag_min"] == 16.5
    assert rep["unacked_ids"] == ["H3"]


def test_detect_recurring_issues() -> None:
    rec = mod.detect_recurring_issues(_entries(), min_occurrences=2)
    assert rec["recurring_count"] == 1
    assert rec["recurring"][0]["issue"] == "dns-latency"
    assert rec["recurring"][0]["occurrences"] == 2


def test_score_handoff_readiness() -> None:
    sc = mod.score_handoff_readiness(_entries())
    by_id = {s["id"]: s for s in sc["scores"]}
    assert by_id["H1"]["score"] == 100.0
    assert by_id["H1"]["band"] == "green"
    assert by_id["H2"]["score"] == 50.0
    assert by_id["H2"]["band"] == "red"
    assert by_id["H3"]["band"] == "red"
    assert sc["red_count"] == 2


def test_render_handoff_markdown() -> None:
    md = mod.render_handoff_markdown(_entries(), title="Weekly Handoffs")
    assert "# Weekly Handoffs" in md["content"]
    assert "| H1 |" in md["content"]
    assert "unacked" in md["content"]


def test_validation_errors() -> None:
    assert mod.handle_tool("track_ack_sla", {"entries": [{"id": "BAD", "handoff_min": 50, "ack_min": 10}]})["ok"] is False
    assert mod.handle_tool("detect_recurring_issues", {"entries": _entries(), "min_occurrences": 1})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "detect_recurring_issues", "--args", json.dumps({"entries": _entries()})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["recurring_count"] == 1
