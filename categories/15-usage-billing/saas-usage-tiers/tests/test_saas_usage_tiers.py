"""Unit tests for saas-usage-tiers."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_customer_migration,
    compare_pricing_models,
    handle_tool_call,
    optimize_hybrid_tier,
    usage_distribution_summary,
)
from src.saas_usage_tiers import main

SAMPLE_CUSTOMERS = [
    {"customer_id": "small-1", "seats": 2, "usage_units": 300},
    {"customer_id": "small-2", "seats": 3, "usage_units": 600},
    {"customer_id": "mid-1", "seats": 5, "usage_units": 1500},
    {"customer_id": "mid-2", "seats": 6, "usage_units": 2200},
    {"customer_id": "power-1", "seats": 2, "usage_units": 18000},
]


def test_compare_pricing_models_metrics() -> None:
    res = compare_pricing_models(SAMPLE_CUSTOMERS, seat_price_usd=50.0, unit_price_usd=0.05)
    assert res["plugin_id"] == PLUGIN_ID
    assert res["customer_count"] == 5
    by_type = {m["model_type"]: m for m in res["models"]}
    assert by_type["seat"]["committed_revenue_pct"] == 100.0
    assert by_type["usage"]["committed_revenue_pct"] == 0.0
    assert by_type["seat"]["unprofitable_customers"] == 1
    assert res["winners"]["most_predictable"] == "seat"


def test_analyze_customer_migration_flags_shock() -> None:
    res = analyze_customer_migration(
        SAMPLE_CUSTOMERS,
        from_model="seat",
        to_model="usage",
        seat_price_usd=50.0,
        unit_price_usd=0.08,
        shock_threshold_pct=25.0,
    )
    assert "power-1" in res["shock_customer_ids"]
    assert res["net_mrr_delta_usd"] > 0.0
    assert res["counts"]["increased"] >= 1


def test_optimize_hybrid_tier_respects_shock_cap() -> None:
    res = optimize_hybrid_tier(
        SAMPLE_CUSTOMERS,
        candidate_plans=[
            {"name": "gentle", "base_usd": 49.0, "included_units": 2000.0, "overage_unit_price_usd": 0.04},
            {"name": "steep", "base_usd": 250.0, "included_units": 500.0, "overage_unit_price_usd": 0.10},
        ],
        max_shock_share_pct=40.0,
    )
    assert res["recommended"] is not None
    assert res["recommended"]["name"] == "gentle"
    assert res["recommended"]["shock_share_pct"] <= 40.0


def test_usage_distribution_summary_detects_skew() -> None:
    res = usage_distribution_summary(SAMPLE_CUSTOMERS)
    assert res["customer_count"] == 5
    assert res["usage_quantiles"]["p90"] > res["usage_quantiles"]["p50"]
    assert res["units_per_seat_p90_to_p50_ratio"] > 3.0
    assert res["suggested_model"] == "hybrid"


def test_usage_distribution_uniform_suggests_seat() -> None:
    uniform = [
        {"customer_id": f"u-{i}", "seats": 5, "usage_units": 1000 + i * 20}
        for i in range(4)
    ]
    res = usage_distribution_summary(uniform)
    assert res["suggested_model"] == "seat"


def test_compare_single_customer_edge_case() -> None:
    res = compare_pricing_models([{"customer_id": "solo", "seats": 1, "usage_units": 0}])
    assert res["customer_count"] == 1
    by_type = {m["model_type"]: m for m in res["models"]}
    assert by_type["usage"]["total_mrr_usd"] == 0.0
    assert by_type["seat"]["revenue_cv"] == 0.0


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        compare_pricing_models([])
    with pytest.raises(ValueError, match="Duplicate"):
        compare_pricing_models([{"customer_id": "x"}, {"customer_id": "x"}])
    with pytest.raises(ValueError, match="from_model"):
        analyze_customer_migration(SAMPLE_CUSTOMERS, from_model="flat")
    with pytest.raises(ValueError, match="non-empty"):
        optimize_hybrid_tier(SAMPLE_CUSTOMERS, candidate_plans=[])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("invalid_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("usage_distribution_summary", {"customers": SAMPLE_CUSTOMERS})
    assert out["plugin_id"] == PLUGIN_ID
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
