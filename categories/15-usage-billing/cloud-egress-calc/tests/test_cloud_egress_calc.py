"""Unit tests for cloud-egress-calc."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    calculate_tiered_egress,
    estimate_storage_bill,
    forecast_growth_curve,
    handle_tool_call,
    optimize_lifecycle_policy,
)
from src.cloud_egress_calc import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-cloud-egress-calc"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "estimate_storage_bill",
        "calculate_tiered_egress",
        "optimize_lifecycle_policy",
        "forecast_growth_curve",
    }


def test_estimate_storage_bill_with_replication():
    res = estimate_storage_bill(
        tier_allocations=[
            {"tier": "standard", "gb_stored": 1000, "put_requests": 100_000, "get_requests": 1_000_000},
            {"tier": "archive", "gb_stored": 5000, "retrieved_gb": 50},
        ],
        replication_regions=1,
        monthly_new_gb=200,
    )
    assert res["total_primary_gb"] == pytest.approx(6000.0)
    assert res["replication_transfer_cost_usd"] == pytest.approx(4.0)
    assert res["monthly_total_usd"] > res["storage_cost_usd"]


def test_tiered_egress_free_tier_and_brackets():
    free = calculate_tiered_egress(80.0)
    assert free["origin_direct_cost_usd"] == 0.0

    heavy = calculate_tiered_egress(20_000.0)
    assert heavy["origin_direct_cost_usd"] > 1_500.0
    assert len(heavy["direct_brackets"]) == 3


def test_cdn_offload_reduces_egress_cost():
    res = calculate_tiered_egress(30_000.0, cdn_offload_ratio=0.7, cdn_per_gb_usd=0.025)
    assert res["optimized_total_cost_usd"] < res["origin_direct_cost_usd"]
    assert res["monthly_savings_usd"] > 500.0
    assert res["savings_pct"] > 30.0


def test_optimize_lifecycle_policy_savings():
    res = optimize_lifecycle_policy(total_gb=50_000.0, avg_object_mb=8.0)
    assert res["recommended"] == "lifecycle_tiered"
    assert res["monthly_savings_usd"] > 0
    assert res["savings_pct"] > 40.0


def test_optimize_lifecycle_bad_shares():
    with pytest.raises(ValueError):
        optimize_lifecycle_policy(total_gb=1000.0, standard_share=0.5, infrequent_share=0.5, archive_share=0.5)


def test_forecast_growth_curve_and_dispatch():
    res = handle_tool_call(
        "forecast_growth_curve",
        {
            "months": 6,
            "initial_storage_gb": 1000,
            "monthly_added_gb": 200,
            "initial_egress_gb": 500,
            "monthly_growth_rate": 0.15,
            "cdn_offload_ratio": 0.5,
        },
    )
    assert len(res["timeline"]) == 6
    assert res["ending_storage_gb"] > 2000.0
    assert res["cumulative_tco_usd"] > res["timeline"][-1]["monthly_total_usd"]


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        estimate_storage_bill([])
    with pytest.raises(ValueError):
        estimate_storage_bill([{"tier": "glacier_unknown", "gb_stored": 10}])
    with pytest.raises(ValueError):
        calculate_tiered_egress(100, cdn_offload_ratio=1.5)
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
