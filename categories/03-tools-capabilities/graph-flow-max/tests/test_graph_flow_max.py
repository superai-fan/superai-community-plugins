"""Tests for superai-graph-flow-max."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

PLUGIN_DIR = Path(__file__).resolve().parent.parent

CLRS_EDGES = [
    {"from": "S", "to": "A", "capacity": 16},
    {"from": "S", "to": "B", "capacity": 13},
    {"from": "A", "to": "B", "capacity": 10},
    {"from": "B", "to": "A", "capacity": 4},
    {"from": "A", "to": "C", "capacity": 12},
    {"from": "C", "to": "B", "capacity": 9},
    {"from": "B", "to": "D", "capacity": 14},
    {"from": "D", "to": "C", "capacity": 7},
    {"from": "C", "to": "T", "capacity": 20},
    {"from": "D", "to": "T", "capacity": 4},
]


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_DIR / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id",
        "slug",
        "name_en",
        "name_zh",
        "version",
        "category",
        "execution_mode",
        "compat",
        "license",
        "intent_tags",
        "summary_en",
        "summary_zh",
        "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-graph-flow-max"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["homepage"].endswith("/plugins/graph-flow-max")
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)
    assert len(TOOL_SPEC) == 4


def test_max_flow_edmonds_karp_clrs() -> None:
    res = handle_tool("max_flow", {"source": "S", "sink": "T", "edges": CLRS_EDGES, "algorithm": "edmonds_karp"})
    assert res["ok"] is True
    assert res["result"]["max_flow"] == pytest.approx(23.0)
    assert res["result"]["augmenting_path_count"] >= 2


def test_max_flow_dinic_matches_ek() -> None:
    res = handle_tool("max_flow", {"source": "S", "sink": "T", "edges": CLRS_EDGES, "algorithm": "dinic"})
    assert res["ok"] is True
    assert res["result"]["max_flow"] == pytest.approx(23.0)


def test_min_cut_equals_max_flow() -> None:
    res = handle_tool("min_cut", {"source": "S", "sink": "T", "edges": CLRS_EDGES})
    assert res["ok"] is True
    data = res["result"]
    assert data["max_flow"] == pytest.approx(23.0)
    assert data["cut_value"] == pytest.approx(23.0)
    assert "S" in data["s_side"]
    assert "T" in data["t_side"]
    assert len(data["cut_edges"]) >= 2


def test_min_cost_flow_chooses_cheaper_path() -> None:
    edges = [
        {"from": "S", "to": "A", "capacity": 4, "cost": 2},
        {"from": "A", "to": "T", "capacity": 4, "cost": 2},
        {"from": "S", "to": "B", "capacity": 4, "cost": 10},
        {"from": "B", "to": "T", "capacity": 4, "cost": 1},
    ]
    res = handle_tool("min_cost_flow", {"source": "S", "sink": "T", "edges": edges, "target_flow": 5})
    assert res["ok"] is True
    data = res["result"]
    assert data["target_met"] is True
    assert data["total_flow"] == pytest.approx(5.0)
    # 4 units via A (cost 4*4=16) + 1 unit via B (cost 11) = 27
    assert data["total_cost"] == pytest.approx(27.0)


def test_multi_source_sink_with_caps() -> None:
    edges = [
        {"from": "S1", "to": "M", "capacity": 10},
        {"from": "S2", "to": "M", "capacity": 10},
        {"from": "M", "to": "T1", "capacity": 6},
        {"from": "M", "to": "T2", "capacity": 9},
    ]
    res = handle_tool(
        "multi_source_flow",
        {
            "sources": [{"node": "S1", "supply": 5}, {"node": "S2", "supply": 7}],
            "sinks": [{"node": "T1", "demand": 10}, {"node": "T2", "demand": 10}],
            "edges": edges,
        },
    )
    assert res["ok"] is True
    assert res["result"]["max_flow"] == pytest.approx(12.0)


def test_disconnected_network_zero_flow() -> None:
    edges = [{"from": "S", "to": "A", "capacity": 5}, {"from": "B", "to": "T", "capacity": 5}]
    res = handle_tool("max_flow", {"source": "S", "sink": "T", "edges": edges})
    assert res["ok"] is True
    assert res["result"]["max_flow"] == pytest.approx(0.0)


def test_error_handling_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("max_flow", {"source": "S", "sink": "S", "edges": []})["ok"] is False
    assert handle_tool("max_flow", {"source": "S", "sink": "T", "edges": [{"from": "S", "to": "T", "capacity": -1}]})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "max_flow", "--args", '{"source":"S","sink":"T","edges":[{"from":"S","to":"T","capacity":9}]}'])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["max_flow"] == pytest.approx(9.0)
    assert main(["--tool", "max_flow", "--args", "{bad"]) == 1
