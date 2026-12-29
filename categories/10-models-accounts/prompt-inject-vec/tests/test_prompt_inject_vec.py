"""Tests for superai-prompt-inject-vec."""

from __future__ import annotations

import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

ROOT = Path(__file__).resolve().parent.parent


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-prompt-inject-vec"
    assert manifest["slug"] == "prompt-inject-vec"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/prompt-inject-vec"
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10 and len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert 12 <= len(manifest["summary_en"]) <= 280
    assert 8 <= len(manifest["summary_zh"]) <= 200
    assert len(TOOL_SPEC) == 4


def test_list_defense_controls_filters() -> None:
    all_res = handle_tool("list_defense_controls", {})
    assert all_res["ok"] is True
    assert all_res["result"]["count"] == 12

    tool_res = handle_tool("list_defense_controls", {"layer": "tool_boundary", "severity": "critical"})
    assert tool_res["ok"] is True
    assert [c["id"] for c in tool_res["result"]["controls"]] == ["DEF-07"]


def test_score_defense_coverage_hardened_and_gaps() -> None:
    all_ok = {f"DEF-{i:02d}": "implemented" for i in range(1, 13)}
    hard = handle_tool("score_defense_coverage", {"statuses": all_ok, "profile": "agent"})
    assert hard["ok"] is True
    assert hard["result"]["coverage_score"] == 100.0
    assert hard["result"]["maturity_tier"] == "hardened"
    assert hard["result"]["critical_gap_count"] == 0

    partial = handle_tool("score_defense_coverage", {"statuses": {"DEF-01": "partial", "DEF-03": "missing"}, "profile": "chat"})
    assert partial["ok"] is True
    assert partial["result"]["maturity_tier"] == "initial"
    assert partial["result"]["critical_gap_count"] >= 2


def test_audit_prompt_guardrails_prod_ready_and_gaps() -> None:
    strong = {
        "delimit_untrusted_data": True,
        "strict_output_schema": True,
        "pii_redaction": True,
        "tool_allowlist": ["search_docs"],
        "human_approval_high_risk": True,
        "audit_logging": True,
        "max_loop_depth": 6,
        "max_input_tokens": 8192,
    }
    ok_res = handle_tool("audit_prompt_guardrails", {"policy": strong})
    assert ok_res["ok"] is True
    assert ok_res["result"]["ready_for_prod"] is True
    assert ok_res["result"]["score_pct"] == 100.0

    weak = handle_tool("audit_prompt_guardrails", {"policy": {"max_loop_depth": 99}})
    assert weak["ok"] is True
    assert weak["result"]["ready_for_prod"] is False
    assert len(weak["result"]["findings"]) == 8


def test_build_qa_checklist_profile_and_exclude() -> None:
    res = handle_tool("build_qa_checklist", {"profile": "chat", "exclude_ids": ["DEF-11"]})
    assert res["ok"] is True
    ids = {i["id"] for i in res["result"]["items"]}
    assert "DEF-11" not in ids
    assert "DEF-07" not in ids
    assert res["result"]["items"][0]["severity"] == "critical"


def test_profile_filtering_rag_vs_agent() -> None:
    rag = handle_tool("list_defense_controls", {"profile": "rag"})
    agent = handle_tool("list_defense_controls", {"profile": "agent"})
    assert rag["result"]["count"] < agent["result"]["count"]


def test_error_handling() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("list_defense_controls", {"profile": "invalid"})["ok"] is False
    assert handle_tool("score_defense_coverage", {"statuses": {"DEF-01": "bogus"}})["ok"] is False
    assert handle_tool("audit_prompt_guardrails", {"policy": "bad"})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "build_qa_checklist", "--args", json.dumps({"profile": "chat"})])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["item_count"] >= 5
    assert main(["--tool", "build_qa_checklist", "--args", "{bad"]) == 1
