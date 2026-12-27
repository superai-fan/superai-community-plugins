"""Unit tests for cloud-log-cost."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_metric_cardinality,
    compare_retention_tiers,
    estimate_observability_bill,
    handle_tool_call,
    simulate_log_drop_rules,
)
from src.cloud_log_cost import main


def test_estimate_observability_bill_breakdown() -> None:
    res = estimate_observability_bill(
        daily_log_gb=100.0,
        hot_retention_days=30,
        cold_retention_days=60,
        custom_metric_series=20000,
        daily_trace_gb=40.0,
        trace_sample_rate_pct=25.0,
    )
    assert res["plugin_id"] == PLUGIN_ID
    bd = res["breakdown_monthly_usd"]
    assert bd["log_ingestion_usd"] == pytest.approx(1500.0)
    assert bd["metrics_usd"] == pytest.approx(100.0)
    assert bd["traces_usd"] == pytest.approx(180.0)
    assert res["total_annual_usd"] == pytest.approx(res["total_monthly_usd"] * 12.0, abs=0.2)


def test_simulate_log_drop_rules_saves_money() -> None:
    res = simulate_log_drop_rules(
        [
            {"stream": "healthcheck", "daily_gb": 40.0, "drop_pct": 100.0},
            {"stream": "debug", "daily_gb": 30.0, "drop_pct": 80.0},
            {"stream": "errors", "daily_gb": 10.0, "drop_pct": 0.0},
        ]
    )
    assert res["daily_gb_before"] == pytest.approx(80.0)
    assert res["daily_gb_after"] == pytest.approx(16.0)
    assert res["savings_pct"] == pytest.approx(80.0, abs=0.1)


def test_analyze_metric_cardinality_flags_culprit() -> None:
    res = analyze_metric_cardinality(
        [
            {"metric_name": "http_req_total", "active_series": 50000, "label_cardinalities": {"user_id": 5000, "status": 5}},
            {"metric_name": "cpu_usage", "active_series": 200, "label_cardinalities": {"host": 20}},
        ],
        high_cardinality_threshold=5000,
    )
    assert res["high_cardinality_count"] == 1
    top = res["metrics"][0]
    assert top["metric_name"] == "http_req_total"
    assert top["top_cardinality_label"] == "user_id"
    assert top["potential_monthly_savings_usd"] > 200.0


def test_compare_retention_tiers_prefers_shorter_hot() -> None:
    res = compare_retention_tiers(daily_log_gb=100.0, total_retention_days=90, hot_day_options=[7, 30, 90])
    assert len(res["tiers"]) == 3
    assert res["lowest_cost_tier"]["hot_days"] == 7
    assert res["tiers"][0]["storage_monthly_usd"] < res["tiers"][-1]["storage_monthly_usd"]


def test_zero_volumes_return_zero_bill() -> None:
    res = estimate_observability_bill(daily_log_gb=0.0)
    assert res["total_monthly_usd"] == 0.0


def test_trace_sampling_scales_cost() -> None:
    full = estimate_observability_bill(daily_log_gb=0.0, daily_trace_gb=100.0, trace_sample_rate_pct=100.0)
    sampled = estimate_observability_bill(daily_log_gb=0.0, daily_trace_gb=100.0, trace_sample_rate_pct=10.0)
    assert sampled["total_monthly_usd"] == pytest.approx(full["total_monthly_usd"] * 0.1)


def test_validation_errors_including_empty_lists() -> None:
    with pytest.raises(ValueError, match="compression_ratio"):
        estimate_observability_bill(daily_log_gb=10.0, compression_ratio=0.5)
    with pytest.raises(ValueError, match="non-empty"):
        simulate_log_drop_rules([])
    with pytest.raises(ValueError, match="non-empty"):
        analyze_metric_cardinality([])
    with pytest.raises(ValueError, match="non-empty"):
        compare_retention_tiers(daily_log_gb=10.0, hot_day_options=[])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("estimate_observability_bill", {"daily_log_gb": 25.0})
    assert out["plugin_id"] == PLUGIN_ID
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
