"""Unit tests for agent-graph-router plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_graph_metrics,
    handle_tool_call,
    render_mermaid,
    simulate_graph,
    validate_graph,
)
from src.agent_graph_router import main


def _branching_graph() -> dict:
    return {
        "name": "triage_flow",
        "entry": "intake",
        "max_hops": 10,
        "nodes": [
            {"id": "intake", "label": "Intake (User)", "type": "agent", "group": "front", "state_updates": {"steps": {"$op": "inc", "value": 1}}},
            {"id": "route", "label": "Decision Router", "type": "router", "group": "front"},
            {"id": "retry", "label": "Refiner", "type": "agent", "group": "core", "max_visits": 2, "state_updates": {"retries": {"$op": "inc", "value": 1}, "score": 0.9}},
            {"id": "done", "label": "Final Answer", "type": "terminal", "group": "out"},
        ],
        "edges": [
            {"source": "intake", "target": "route"},
            {"source": "route", "target": "done", "condition": {"op": "gte", "field": "score", "value": 0.8}, "label": "pass"},
            {"source": "route", "target": "retry", "condition": {"op": "default"}, "label": "refine"},
            {"source": "retry", "target": "route"},
        ],
    }


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-agent-graph-router"
    names = [t["name"] for t in TOOL_SPEC]
    assert set(names) == {"validate_graph", "simulate_graph", "render_mermaid", "compute_graph_metrics"}


def test_validate_valid_bounded_cycle_graph():
    result = validate_graph(_branching_graph())
    assert result["valid"] is True
    assert result["summary"]["errors"] == 0
    assert result["summary"]["warnings"] == 0
    assert result["summary"]["cycle_count"] == 1
    assert result["summary"]["is_dag"] is False
    assert result["cycles"][0]["bounded"] is True


def test_validate_detects_orphans_dead_ends_and_missing_refs():
    bad = {
        "entry": "start",
        "nodes": [
            {"id": "start", "type": "agent"},
            {"id": "dead", "type": "agent"},
            {"id": "orphan", "type": "agent"},
        ],
        "edges": [
            {"source": "start", "target": "dead"},
            {"source": "start", "target": "ghost"},
        ],
    }
    res = validate_graph(bad)
    codes = {d["code"] for d in res["diagnostics"]}
    assert res["valid"] is False
    assert "DEAD_END_NODE" in codes
    assert "MISSING_EDGE_TARGET" in codes
    assert "ORPHAN_NODE" in codes
    assert "NO_TERMINAL_NODE" in codes


def test_validate_strict_mode_flags_unbounded_cycle():
    graph = {
        "entry": "a",
        "nodes": [{"id": "a"}, {"id": "b"}, {"id": "end", "type": "terminal"}],
        "edges": [
            {"source": "a", "target": "b"},
            {"source": "b", "target": "a", "condition": {"op": "eq", "field": "ok", "value": False}},
            {"source": "b", "target": "end", "condition": {"op": "default"}},
        ],
    }
    assert validate_graph(graph, strict=False)["valid"] is True
    assert validate_graph(graph, strict=True)["valid"] is False


def test_validate_rejects_bad_condition_operator():
    graph = {
        "entry": "a",
        "nodes": [{"id": "a"}, {"id": "b", "type": "terminal"}],
        "edges": [{"source": "a", "target": "b", "condition": {"op": "magic", "field": "x", "value": 1}}],
    }
    res = validate_graph(graph)
    assert res["valid"] is False
    assert any(d["code"] == "INVALID_CONDITION" for d in res["diagnostics"])


def test_simulate_deterministic_and_checkpoint_resume():
    graph = _branching_graph()
    sim = simulate_graph(graph, initial_state={"score": 0.4}, checkpoint_interval=1)
    assert sim["status"] == "completed"
    assert sim["stop_reason"] == "terminal"
    assert sim["final_node"] == "done"
    assert sim["final_state"]["retries"] == 1
    assert sim["final_state"]["score"] == 0.9
    assert len(sim["checkpoints"]) >= 2

    mid_cp = sim["checkpoints"][1]
    resumed = simulate_graph(graph, checkpoint=mid_cp)
    assert resumed["status"] == "completed"
    assert resumed["resumed_from"] == mid_cp["node"]
    assert resumed["final_state_hash"] == sim["final_state_hash"]


def test_simulate_max_hops_and_max_visits_guards():
    loop_graph = {
        "entry": "loop",
        "nodes": [{"id": "loop", "type": "agent", "max_visits": 3}],
        "edges": [{"source": "loop", "target": "loop"}],
    }
    res_visits = simulate_graph(loop_graph, max_hops=10)
    assert res_visits["stop_reason"] == "max_visits_exceeded"
    res_hops = simulate_graph(
        {"entry": "loop", "nodes": [{"id": "loop"}], "edges": [{"source": "loop", "target": "loop"}]},
        max_hops=4,
    )
    assert res_hops["stop_reason"] == "max_hops_exceeded"
    assert res_hops["total_hops"] == 4


def test_simulate_compound_boolean_conditions():
    graph = {
        "entry": "check",
        "nodes": [
            {"id": "check", "type": "router"},
            {"id": "approve", "type": "terminal"},
            {"id": "reject", "type": "terminal"},
        ],
        "edges": [
            {
                "source": "check",
                "target": "approve",
                "condition": {
                    "and": [
                        {"op": "in", "field": "role", "value": ["admin", "reviewer"]},
                        {"op": "contains", "field": "tags", "value": "safe"},
                        {"not": {"op": "truthy", "field": "blocked"}},
                    ]
                },
            },
            {"source": "check", "target": "reject", "condition": {"op": "default"}},
        ],
    }
    res_ok = simulate_graph(graph, initial_state={"role": "reviewer", "tags": ["safe", "fast"], "blocked": False})
    assert res_ok["final_node"] == "approve"
    res_no = simulate_graph(graph, initial_state={"role": "reviewer", "tags": ["safe"], "blocked": True})
    assert res_no["final_node"] == "reject"


def test_render_mermaid_with_subgraphs_and_trace_overlay():
    graph = _branching_graph()
    sim = simulate_graph(graph, initial_state={"score": 0.2})
    rendered = render_mermaid(graph, direction="LR", trace=sim["trace"])
    m = rendered["mermaid"]
    assert m.startswith("flowchart LR")
    assert "subgraph front" in m
    assert "Intake (User)" in m
    assert "classDef visited" in m
    assert rendered["highlighted_edges"] >= 3


def test_compute_graph_metrics_detects_sink_trap():
    graph = {
        "entry": "start",
        "nodes": [
            {"id": "start"},
            {"id": "t1"},
            {"id": "t2"},
            {"id": "done", "type": "terminal"},
        ],
        "edges": [
            {"source": "start", "target": "done", "condition": {"op": "truthy", "field": "ok"}},
            {"source": "start", "target": "t1", "condition": {"op": "default"}},
            {"source": "t1", "target": "t2"},
            {"source": "t2", "target": "t1"},
        ],
    }
    metrics = compute_graph_metrics(graph)
    assert metrics["sink_scc_traps"] == [["t1", "t2"]]
    assert set(metrics["nodes_without_terminal_path"]) == {"t1", "t2"}
    assert metrics["shortest_hops_from_entry"]["done"] == 1
    assert metrics["structural_risk_score"] >= 50
    assert "start" in metrics["dominators"]["t1"]


def test_handle_tool_call_and_errors():
    res = handle_tool_call("validate_graph", {"graph": _branching_graph()})
    assert res["valid"] is True
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nonexistent_tool", {})
    with pytest.raises(ValueError, match="non-empty list"):
        handle_tool_call("validate_graph", {"graph": {"nodes": [], "edges": []}})


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
    payload = json.dumps({"graph": _branching_graph()})
    assert main(["--tool", "compute_graph_metrics", "--args", payload]) == 0
    metrics = json.loads(capsys.readouterr().out)
    assert "degree_stats" in metrics
