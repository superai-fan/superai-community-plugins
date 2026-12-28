"""Unit tests for infra-rightsize."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_fleet_rightsizing,
    handle_tool_call,
    rank_savings_opportunities,
    recommend_instance_sku,
    summarize_utilization_stats,
)
from src.infra_rightsize import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-infra-rightsize"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "summarize_utilization_stats",
        "recommend_instance_sku",
        "audit_fleet_rightsizing",
        "rank_savings_opportunities",
    }


def test_summarize_utilization_stats():
    res = summarize_utilization_stats([10, 20, 30, 40, 80], [25, 30, 35, 40, 50])
    assert res["cpu_pct"]["max"] == 80.0
    assert res["cpu_pct"]["p95"] >= res["cpu_pct"]["p50"]


def test_recommend_downsize():
    res = recommend_instance_sku("m-16x64", [10, 12, 14, 15], [12, 14, 15, 16])
    assert res["action"] == "downsize"
    assert res["annual_savings_usd"] > 1000.0


def test_recommend_upsize():
    res = recommend_instance_sku("s-2x4", [90, 95, 98], [88, 92, 95])
    assert res["action"] == "upsize"
    assert res["monthly_savings_usd"] < 0


def test_recommend_optimal():
    res = recommend_instance_sku("m-4x16", [60, 62, 65], [60, 63, 66])
    assert res["action"] == "optimal"
    assert res["recommended_sku"] == "m-4x16"


def test_audit_fleet_identifies_idle_and_savings():
    nodes = [
        {"node_id": "n1", "current_sku": "m-16x64", "cpu_pct_samples": [15, 18, 20], "ram_pct_samples": [20, 22, 24]},
        {"node_id": "n2", "current_sku": "m-8x32", "cpu_pct_samples": [1, 2, 2], "ram_pct_samples": [5, 6, 7]},
    ]
    res = audit_fleet_rightsizing(nodes)
    assert res["action_counts"]["downsize"] == 1
    assert res["action_counts"]["idle_candidate"] == 1
    assert res["net_annual_savings_usd"] > 0


def test_rank_savings_opportunities_and_dispatch():
    nodes = [
        {"node_id": "big", "current_sku": "m-32x128", "cpu_pct_samples": [10, 12], "ram_pct_samples": [10, 12]},
        {"node_id": "small", "current_sku": "m-4x16", "cpu_pct_samples": [15, 18], "ram_pct_samples": [15, 18]},
    ]
    res = handle_tool_call("rank_savings_opportunities", {"nodes": nodes, "top_n": 1})
    assert res["opportunity_count"] == 2
    assert res["top_opportunities"][0]["node_id"] == "big"


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        summarize_utilization_stats([], [10])
    with pytest.raises(ValueError):
        recommend_instance_sku("unknown-sku", [10], [10])
    with pytest.raises(ValueError):
        audit_fleet_rightsizing([])
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
