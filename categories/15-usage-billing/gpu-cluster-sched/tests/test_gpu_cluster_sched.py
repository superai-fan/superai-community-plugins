"""Unit tests for gpu-cluster-sched."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    estimate_fleet_cost,
    handle_tool_call,
    model_dynamic_batching,
    simulate_autoscale_curve,
    size_replica_count,
)
from src.gpu_cluster_sched import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-gpu-cluster-sched"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "model_dynamic_batching",
        "size_replica_count",
        "simulate_autoscale_curve",
        "estimate_fleet_cost",
    }


def test_model_dynamic_batching_picks_sla_compliant_max():
    res = model_dynamic_batching(base_latency_ms=100, per_item_latency_ms=25, max_batch_size=32, sla_p95_ms=650)
    assert res["sla_feasible"] is True
    assert 4 <= res["recommended_batch_size"] <= 24
    assert res["recommended_throughput_rps"] > 10.0


def test_model_dynamic_batching_infeasible_sla():
    res = model_dynamic_batching(base_latency_ms=900, per_item_latency_ms=50, sla_p95_ms=200)
    assert res["sla_feasible"] is False
    assert res["recommended_batch_size"] == 1


def test_size_replica_count_with_warm_spare():
    res = size_replica_count(target_rps=30, replica_throughput_rps=10, max_utilization=0.75, warm_spare=1)
    # 30 / (10*0.75) = 4 + 1 spare = 5
    assert res["replicas_required"] == 5
    assert res["active_utilization_pct"] == pytest.approx(60.0)


def test_simulate_autoscale_curve_saves_vs_static():
    curve = [2, 2, 2, 5, 15, 30, 35, 30, 15, 5, 2, 2]
    res = simulate_autoscale_curve(curve, replica_throughput_rps=5, hourly_cost_per_replica_usd=4.0, scale_down_step_cap=2)
    assert res["autoscale_gpu_hours"] < res["static_gpu_hours"]
    assert res["cost_savings_usd"] > 0
    assert res["overloaded_hours"] == 0


def test_estimate_fleet_cost_and_dispatch():
    res = handle_tool_call(
        "estimate_fleet_cost",
        {
            "avg_replicas": 10,
            "on_demand_hourly_usd": 4.0,
            "reserved_share": 0.5,
            "reserved_discount_pct": 40.0,
            "spot_share": 0.25,
            "spot_discount_pct": 60.0,
        },
    )
    assert res["mixed_monthly_usd"] < res["all_on_demand_monthly_usd"]
    assert res["savings_pct"] == pytest.approx(35.0)


def test_zero_rps_edge_case():
    res = size_replica_count(target_rps=0, replica_throughput_rps=10, min_replicas=2)
    assert res["replicas_required"] == 2
    assert res["active_utilization_pct"] == 0.0


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        simulate_autoscale_curve([], 10)
    with pytest.raises(ValueError):
        estimate_fleet_cost(5, 3.0, reserved_share=0.7, spot_share=0.5)
    with pytest.raises(ValueError):
        model_dynamic_batching(-1, 5)
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
