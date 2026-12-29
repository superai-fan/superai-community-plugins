"""Tests for superai-rfc-debate-tally."""

from __future__ import annotations

import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


def test_manifest_and_exports() -> None:
    manifest = json.loads((Path(__file__).resolve().parent.parent / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-rfc-debate-tally"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["category"] == "会话与消息"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/rfc-debate-tally")
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])
    assert len(TOOL_SPEC) == 5


def test_map_stakeholder_stances_keeps_latest() -> None:
    comments = [
        {"author": "Alice", "text": "-1 block until benchmark runs"},
        {"author": "Bob", "text": "+1 LGTM"},
        {"author": "Alice", "text": "+1 approved after seeing numbers"},
        {"author": "Lin", "text": "有顾虑：回滚方案待补充"},
    ]
    res = handle_tool("map_stakeholder_stances", {"comments": comments})["result"]
    assert res["voter_count"] == 3
    assert res["stance_changes"] == 1
    assert res["counts"]["support"] == 2
    assert res["counts"]["concern"] == 1


def test_extract_unresolved_objections() -> None:
    comments = [
        {"author": "Alice", "text": "-1 oppose: breaks legacy clients"},
        {"author": "Bob", "text": "-1 fixed now", "resolved": True},
        {"author": "Carol", "text": "Concern: latency risk under load"},
    ]
    res = handle_tool("extract_unresolved_objections", {"comments": comments})["result"]
    assert res["objection_count"] == 1
    assert res["concern_count"] == 1


def test_evaluate_quorum_verdict_outcomes() -> None:
    approved = handle_tool(
        "evaluate_quorum_verdict",
        {"comments": [{"author": "Alice", "text": "+1"}, {"author": "Bob", "text": "+1"}, {"author": "Carol", "text": "0"}], "quorum_min": 3, "required_approvers": ["Alice"]},
    )["result"]
    assert approved["verdict"] == "approved"

    blocked = handle_tool(
        "evaluate_quorum_verdict",
        {"comments": [{"author": "Alice", "text": "+1"}, {"author": "Bob", "text": "-1 veto"}], "quorum_min": 2},
    )["result"]
    assert blocked["verdict"] == "blocked"

    no_q = handle_tool(
        "evaluate_quorum_verdict",
        {"comments": [{"author": "Alice", "text": "+1"}], "quorum_min": 3},
    )["result"]
    assert no_q["verdict"] == "no_quorum"


def test_approved_with_concerns() -> None:
    comments = [
        {"author": "Alice", "text": "+1 approve"},
        {"author": "Bob", "text": "+1 support"},
        {"author": "Carol", "text": "Minor concern on docs"},
    ]
    res = handle_tool("evaluate_quorum_verdict", {"comments": comments, "quorum_min": 3})["result"]
    assert res["verdict"] == "approved_with_concerns"


def test_render_rfc_tally_report_formats() -> None:
    comments = [{"author": "Alice", "text": "+1 LGTM"}, {"author": "Bob", "text": "+1"}]
    md = handle_tool("render_rfc_tally_report", {"comments": comments, "quorum_min": 2, "format": "markdown"})
    assert md["ok"] is True
    assert "# RFC Consensus Tally Report" in md["result"]["markdown"]

    js = handle_tool("render_rfc_tally_report", {"comments": comments, "quorum_min": 2, "format": "json"})
    assert js["ok"] is True
    assert js["result"]["format"] == "json"


def test_missing_required_approver_blocks_approval() -> None:
    comments = [{"author": "Alice", "text": "+1"}, {"author": "Bob", "text": "+1"}]
    res = handle_tool("evaluate_quorum_verdict", {"comments": comments, "quorum_min": 2, "required_approvers": ["Lead"]})["result"]
    assert res["verdict"] == "no_quorum"
    assert res["missing_required_approvers"] == ["Lead"]


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("map_stakeholder_stances", {"comments": []})["ok"] is False
    assert handle_tool("render_rfc_tally_report", {"comments": [{"author": "a", "text": "+1"}], "format": "xml"})["ok"] is False

    assert main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == PLUGIN_ID

    assert main(["--tool", "evaluate_quorum_verdict", "--args", json.dumps({"comments": [{"author": "a", "text": "+1"}], "quorum_min": 1})]) == 0
    assert json.loads(capsys.readouterr().out)["result"]["verdict"] == "approved"
