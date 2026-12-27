"""Unit tests for dag-parallel-plan plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    detect_resource_conflicts,
    estimate_speedup,
    handle_tool_call,
    plan_parallel_waves,
    render_waves_mermaid,
)
from src.dag_parallel_plan import main


def _sample_calls() -> list[dict]:
    return [
        {"id": "r1", "tool": "read_doc", "reads": ["doc_a"], "duration_ms": 100},
        {"id": "r2", "tool": "read_doc", "reads": ["doc_a"], "duration_ms": 120},
        {"id": "w1", "tool": "write_doc", "writes": ["doc_a"], "duration_ms": 200},
        {"id": "s1", "tool": "summarize", "deps": ["r1", "r2", "w1"], "reads": ["doc_a"], "duration_ms": 150},
    ]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-dag-parallel-plan"
    assert {t["name"] for t in TOOL_SPEC} == {
        "plan_parallel_waves",
        "detect_resource_conflicts",
        "estimate_speedup",
        "render_waves_mermaid",
    }


def test_plan_parallel_waves_respects_rw_locks():
    plan = plan_parallel_waves(_sample_calls())
    # w1 conflicts with r1/r2 on doc_a, so w1 gets its own wave and r1+r2 run together.
    assert plan["wave_count"] == 3
    for w in plan["waves"]:
        if "w1" in w["calls"]:
            assert w["calls"] == ["w1"]


def test_plan_parallel_waves_max_concurrency():
    calls = [
        {"id": "a", "reads": ["x"], "duration_ms": 100},
        {"id": "b", "reads": ["y"], "duration_ms": 100},
        {"id": "c", "reads": ["z"], "duration_ms": 100},
    ]
    plan = plan_parallel_waves(calls, max_concurrency=2)
    assert plan["max_wave_width"] == 2
    assert plan["wave_count"] == 2


def test_detect_resource_conflicts():
    res = detect_resource_conflicts(_sample_calls())
    assert res["conflict_pair_count"] >= 2
    kinds = {c["kind"] for p in res["pairs"] for c in p["conflicts"]}
    assert "write_read" in kinds or "read_write" in kinds


def test_estimate_speedup():
    est = estimate_speedup(_sample_calls())
    assert est["serial_duration_ms"] == 570
    assert est["parallel_duration_ms"] < est["serial_duration_ms"]
    assert est["speedup_ratio"] > 1.0


def test_render_waves_mermaid():
    plan = plan_parallel_waves(_sample_calls())
    m = render_waves_mermaid(plan, direction="TD")
    assert m["mermaid"].startswith("flowchart TD")
    assert "subgraph wave_1" in m["mermaid"]


def test_handle_tool_call_and_errors():
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    with pytest.raises(ValueError, match="cycle"):
        plan_parallel_waves([{"id": "a", "deps": ["b"]}, {"id": "b", "deps": ["a"]}])
    res = handle_tool_call("estimate_speedup", {"calls": _sample_calls()})
    assert res["speedup_ratio"] > 1.0


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"calls": _sample_calls()})
    assert main(["--tool", "plan_parallel_waves", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["wave_count"] == 3
