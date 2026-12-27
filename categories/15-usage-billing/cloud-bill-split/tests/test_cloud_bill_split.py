"""Unit tests for cloud-bill-split."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    aggregate_by_cost_center,
    allocate_cluster_costs,
    analyze_idle_and_slack,
    compare_attribution_modes,
    handle_tool_call,
)
from src.cloud_bill_split import main

SAMPLE_CLUSTER = {
    "node_cost_usd": 10000.0,
    "storage_cost_usd": 2000.0,
    "network_cost_usd": 500.0,
    "total_cpu_cores": 100.0,
    "total_ram_gb": 400.0,
    "cpu_cost_weight": 0.6,
}

SAMPLE_NAMESPACES = [
    {
        "name": "api-prod",
        "cost_center": "core",
        "cpu_request": 40.0,
        "ram_request_gb": 160.0,
        "cpu_used": 30.0,
        "ram_used_gb": 120.0,
        "storage_gb": 500.0,
    },
    {
        "name": "ml-batch",
        "cost_center": "ai-lab",
        "cpu_request": 30.0,
        "ram_request_gb": 120.0,
        "cpu_used": 10.0,
        "ram_used_gb": 40.0,
        "storage_gb": 1500.0,
    },
    {
        "name": "web-ui",
        "cost_center": "core",
        "cpu_request": 10.0,
        "ram_request_gb": 40.0,
        "cpu_used": 8.0,
        "ram_used_gb": 36.0,
        "storage_gb": 0.0,
    },
]


def test_allocate_cluster_costs_proportional_reconciles() -> None:
    res = allocate_cluster_costs(SAMPLE_CLUSTER, SAMPLE_NAMESPACES, idle_mode="proportional")
    assert res["plugin_id"] == PLUGIN_ID
    assert res["cluster_bill"]["total_bill_usd"] == pytest.approx(12500.0)
    assert res["cluster_bill"]["idle_overhead_usd"] == pytest.approx(2000.0)
    assert res["reconciled_total_usd"] == pytest.approx(12500.0, abs=0.05)
    assert res["allocations"][0]["name"] == "api-prod"


def test_allocate_cluster_costs_unallocated_pool_mode() -> None:
    res = allocate_cluster_costs(SAMPLE_CLUSTER, SAMPLE_NAMESPACES, idle_mode="unallocated_pool")
    assert res["cluster_bill"]["unallocated_pool_usd"] == pytest.approx(2000.0)
    assert all(row["idle_cost_usd"] == 0.0 for row in res["allocations"])
    assert res["reconciled_total_usd"] == pytest.approx(12500.0, abs=0.05)


def test_allocate_cluster_costs_equal_split_idle() -> None:
    res = allocate_cluster_costs(SAMPLE_CLUSTER, SAMPLE_NAMESPACES, idle_mode="equal_split")
    for row in res["allocations"]:
        assert row["idle_cost_usd"] == pytest.approx(2000.0 / 3.0, abs=0.02)


def test_allocate_cluster_costs_handles_overcommit() -> None:
    over = [
        {"name": "ns-a", "cpu_request": 80.0, "ram_request_gb": 320.0},
        {"name": "ns-b", "cpu_request": 80.0, "ram_request_gb": 320.0},
    ]
    res = allocate_cluster_costs(SAMPLE_CLUSTER, over, idle_mode="proportional")
    assert res["cluster_bill"]["idle_overhead_usd"] == pytest.approx(2000.0)
    assert res["reconciled_total_usd"] == pytest.approx(12500.0, abs=0.05)


def test_analyze_idle_and_slack_flags_underutilized() -> None:
    res = analyze_idle_and_slack(SAMPLE_CLUSTER, SAMPLE_NAMESPACES)
    assert res["cluster_utilization"]["unallocated_cpu_cores"] == pytest.approx(20.0)
    assert res["cluster_utilization"]["unallocated_idle_cost_usd"] == pytest.approx(2000.0)
    top = res["namespaces"][0]
    assert top["name"] == "ml-batch"
    assert top["rightsize_flag"] is True
    assert res["total_recoverable_usd"] > 4000.0


def test_compare_attribution_modes_and_cost_center_rollup() -> None:
    cmp_res = compare_attribution_modes(SAMPLE_CLUSTER, SAMPLE_NAMESPACES)
    assert len(cmp_res["comparison"]) == 3
    assert all(row["max_spread_usd"] > 0.0 for row in cmp_res["comparison"])

    cc_res = aggregate_by_cost_center(SAMPLE_CLUSTER, SAMPLE_NAMESPACES)
    assert len(cc_res["cost_centers"]) == 2
    assert cc_res["cost_centers"][0]["cost_center"] == "core"
    assert sum(c["total_cost_usd"] for c in cc_res["cost_centers"]) == pytest.approx(12500.0, abs=0.05)


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="idle_mode"):
        allocate_cluster_costs(SAMPLE_CLUSTER, SAMPLE_NAMESPACES, idle_mode="invalid")
    with pytest.raises(ValueError, match="non-empty"):
        allocate_cluster_costs(SAMPLE_CLUSTER, [])
    with pytest.raises(ValueError, match="Duplicate"):
        allocate_cluster_costs(SAMPLE_CLUSTER, [{"name": "a"}, {"name": "a"}])
    with pytest.raises(ValueError, match="total_cpu_cores"):
        allocate_cluster_costs({**SAMPLE_CLUSTER, "total_cpu_cores": 0}, SAMPLE_NAMESPACES)
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("analyze_idle_and_slack", {"cluster": SAMPLE_CLUSTER, "namespaces": SAMPLE_NAMESPACES})
    assert out["plugin_id"] == PLUGIN_ID
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
