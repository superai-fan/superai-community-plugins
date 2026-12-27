"""Tests for superai-agent-handoff-spec."""

from __future__ import annotations

import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

ROOT = Path(__file__).resolve().parent.parent

SAMPLE_SPEC = {
    "entry_agent": "triage",
    "terminal_agents": ["responder"],
    "escalation_agents": ["human_review"],
    "max_depth": 4,
    "agents": [
        {"id": "triage"},
        {"id": "researcher"},
        {"id": "reviewer"},
        {"id": "responder"},
        {"id": "human_review"},
    ],
    "edges": [
        {
            "from": "triage",
            "to": "researcher",
            "payload_schema": {
                "required": ["query"],
                "properties": {"query": "string", "priority": "integer"},
                "forbidden": ["raw_token"],
            },
        },
        {"from": "researcher", "to": "reviewer", "max_revisits": 1},
        {"from": "reviewer", "to": "researcher", "max_revisits": 1},
        {"from": "reviewer", "to": "responder"},
        {"from": "reviewer", "to": "human_review", "requires_approval": True},
    ],
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-agent-handoff-spec"
    assert manifest["slug"] == "agent-handoff-spec"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/agent-handoff-spec"
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10 and len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert 12 <= len(manifest["summary_en"]) <= 280
    assert 8 <= len(manifest["summary_zh"]) <= 200
    assert len(TOOL_SPEC) == 4


def test_validate_handoff_graph_valid() -> None:
    res = handle_tool("validate_handoff_graph", {"spec": SAMPLE_SPEC})
    assert res["ok"] is True
    body = res["result"]
    assert body["valid"] is True
    assert body["dead_ends"] == []
    assert body["unreachable"] == []
    assert body["unbounded_cycles"] == []
    assert len(body["cycles"]) == 1


def test_validate_handoff_graph_dead_end_and_unreachable() -> None:
    spec = {
        "entry_agent": "start",
        "terminal_agents": ["done"],
        "agents": [{"id": "start"}, {"id": "stuck"}, {"id": "orphan"}, {"id": "done"}],
        "edges": [{"from": "start", "to": "stuck"}, {"from": "orphan", "to": "done"}],
    }
    res = handle_tool("validate_handoff_graph", {"spec": spec})
    assert res["ok"] is True
    body = res["result"]
    assert body["valid"] is False
    assert body["dead_ends"] == ["stuck"]
    assert body["unreachable"] == ["done", "orphan"]


def test_check_handoff_step_schema_and_limits() -> None:
    ok_res = handle_tool(
        "check_handoff_step",
        {"spec": SAMPLE_SPEC, "from_agent": "triage", "to_agent": "researcher", "payload": {"query": "docs", "priority": 2}, "depth": 1},
    )
    assert ok_res["ok"] is True
    assert ok_res["result"]["allowed"] is True

    bad_res = handle_tool(
        "check_handoff_step",
        {"spec": SAMPLE_SPEC, "from_agent": "triage", "to_agent": "researcher", "payload": {"priority": "high", "raw_token": "x"}, "depth": 5},
    )
    assert bad_res["ok"] is True
    assert bad_res["result"]["allowed"] is False
    assert len(bad_res["result"]["violations"]) == 4


def test_simulate_delegation_path_clean_and_violation() -> None:
    ok_res = handle_tool(
        "simulate_delegation_path",
        {
            "spec": SAMPLE_SPEC,
            "trace": [
                {"from": "triage", "to": "researcher", "payload": {"query": "status"}},
                {"from": "researcher", "to": "reviewer", "payload": {}},
                {"from": "reviewer", "to": "responder", "payload": {}},
            ],
        },
    )
    assert ok_res["ok"] is True
    assert ok_res["result"]["valid"] is True
    assert ok_res["result"]["terminated_cleanly"] is True

    bad_res = handle_tool(
        "simulate_delegation_path",
        {
            "spec": SAMPLE_SPEC,
            "trace": [
                {"from": "triage", "to": "researcher", "payload": {"query": "a"}},
                {"from": "researcher", "to": "reviewer", "payload": {}},
                {"from": "reviewer", "to": "researcher", "payload": {}},
                {"from": "researcher", "to": "reviewer", "payload": {}},
                {"from": "reviewer", "to": "researcher", "payload": {}},
            ],
        },
    )
    assert bad_res["ok"] is True
    assert bad_res["result"]["valid"] is False
    assert bad_res["result"]["terminated_cleanly"] is False
    assert "researcher->reviewer" in bad_res["result"]["repeated_edges"]


def test_audit_escalation_coverage() -> None:
    res = handle_tool("audit_escalation_coverage", {"spec": SAMPLE_SPEC, "max_escalation_hops": 3})
    assert res["ok"] is True
    assert res["result"]["covered"] is True
    assert res["result"]["coverage_ratio"] == 1.0

    tight = handle_tool("audit_escalation_coverage", {"spec": SAMPLE_SPEC, "max_escalation_hops": 1})
    assert tight["ok"] is True
    assert tight["result"]["covered"] is False
    assert "triage" in tight["result"]["uncovered_agents"]


def test_error_handling() -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("validate_handoff_graph", {"spec": {"edges": []}})["ok"] is False
    assert handle_tool("check_handoff_step", {"spec": SAMPLE_SPEC, "from_agent": "triage", "to_agent": "researcher", "payload": "bad"})["ok"] is False
    assert handle_tool("simulate_delegation_path", {"spec": SAMPLE_SPEC, "trace": []})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "validate_handoff_graph", "--args", json.dumps({"spec": SAMPLE_SPEC})])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["valid"] is True
    assert main(["--tool", "validate_handoff_graph", "--args", "{"]) == 1
