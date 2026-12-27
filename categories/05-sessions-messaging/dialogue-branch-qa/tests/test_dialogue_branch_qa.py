"""Tests for dialogue-branch-qa plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import dialogue_branch_qa as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-dialogue-branch-qa"
    assert manifest["slug"] == "dialogue-branch-qa"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_audit_clean_dialogue_graph_passes() -> None:
    nodes = [
        {"id": "greet", "type": "menu", "fallback": "agent", "edges": [{"intent": "billing", "target": "bill"}, {"intent": "bye", "target": "end"}]},
        {"id": "bill", "type": "prompt", "fallback": "agent", "edges": [{"intent": "done", "target": "end"}]},
        {"id": "agent", "type": "handoff"},
        {"id": "end", "type": "end"},
    ]
    res = mod.audit_dialogue_graph("greet", nodes)
    assert res["passed"] is True
    assert res["health_score"] == 100
    assert res["broken_edges"] == []
    assert res["unreachable_nodes"] == []
    assert res["dead_end_nodes"] == []


def test_audit_detects_unreachable_dead_end_broken_and_fallback() -> None:
    nodes = [
        {"id": "start", "type": "prompt", "edges": [{"intent": "go", "target": "dead"}, {"intent": "bad", "target": "missing"}]},
        {"id": "dead", "type": "prompt"},
        {"id": "orphan", "type": "end"},
    ]
    res = mod.audit_dialogue_graph("start", nodes)
    assert res["passed"] is False
    assert res["unreachable_nodes"] == ["orphan"]
    assert res["dead_end_nodes"] == ["dead"]
    assert len(res["broken_edges"]) == 1
    assert "start" in res["missing_fallback_nodes"]


def test_detect_prompt_loops_trap_vs_escapable() -> None:
    trap_nodes = [
        {"id": "s", "type": "prompt", "edges": [{"intent": "a", "target": "l1"}]},
        {"id": "l1", "type": "prompt", "edges": [{"intent": "b", "target": "l2"}]},
        {"id": "l2", "type": "prompt", "edges": [{"intent": "c", "target": "l1"}]},
    ]
    traps = mod.detect_prompt_loops("s", trap_nodes)
    assert traps["loop_count"] == 1
    assert traps["trap_loop_count"] == 1

    ok_nodes = [
        {"id": "s", "type": "prompt", "fallback": "end", "edges": [{"intent": "retry", "target": "s"}]},
        {"id": "end", "type": "end"},
    ]
    escapable = mod.detect_prompt_loops("s", ok_nodes)
    assert escapable["loop_count"] == 1
    assert escapable["trap_loop_count"] == 0


def test_compute_path_metrics() -> None:
    nodes = [
        {"id": "s", "type": "menu", "edges": [{"intent": "a", "target": "n1"}, {"intent": "b", "target": "n2"}]},
        {"id": "n1", "type": "end"},
        {"id": "n2", "type": "prompt", "edges": [{"intent": "ok", "target": "n3"}]},
        {"id": "n3", "type": "handoff"},
    ]
    m = mod.compute_path_metrics("s", nodes)
    assert m["node_count"] == 4
    assert m["reachability_pct"] == 100.0
    assert m["terminal_count"] == 2
    assert m["max_shortest_depth"] == 2


def test_simulate_dialogue_path_intent_and_fallback() -> None:
    nodes = [
        {"id": "greet", "type": "menu", "fallback": "agent", "edges": [{"intent": "billing", "target": "bill"}]},
        {"id": "bill", "type": "prompt", "fallback": "agent", "edges": [{"intent": "done", "target": "end"}]},
        {"id": "agent", "type": "handoff"},
        {"id": "end", "type": "end"},
    ]
    sim_ok = mod.simulate_dialogue_path("greet", nodes, ["billing", "done"])
    assert sim_ok["final_node"] == "end"
    assert sim_ok["status"] == "ended_at_end"

    sim_fb = mod.simulate_dialogue_path("greet", nodes, ["unknown_intent"])
    assert sim_fb["final_node"] == "agent"
    assert sim_fb["status"] == "ended_at_handoff"


def test_render_flow_qa_report_markdown_and_json() -> None:
    audit = mod.audit_dialogue_graph(
        "s",
        [{"id": "s", "type": "prompt", "edges": [{"intent": "x", "target": "ghost"}]}],
    )
    md = mod.render_flow_qa_report(audit, fmt="markdown", title="Bot Graph QA")
    assert "# Bot Graph QA" in md["rendered"]
    assert "## Broken Edges" in md["rendered"]

    js = mod.render_flow_qa_report(audit, fmt="json")
    assert json.loads(js["rendered"])["passed"] is False


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("audit_dialogue_graph", {"start": "missing", "nodes": [{"id": "a"}]})["ok"] is False
    assert mod.handle_tool("audit_dialogue_graph", {"start": "a", "nodes": []})["ok"] is False
    assert mod.handle_tool("render_flow_qa_report", {"audit": {}, "fmt": "xml"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = mod.main([
        "--tool", "audit_dialogue_graph",
        "--args", json.dumps({
            "start": "s",
            "nodes": [{"id": "s", "type": "end"}],
        }),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["passed"] is True
