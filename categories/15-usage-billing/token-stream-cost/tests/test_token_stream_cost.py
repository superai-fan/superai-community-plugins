"""Unit tests for token-stream-cost."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_empirical_stream_logs,
    estimate_abort_refund_savings,
    handle_tool_call,
    model_lognormal_output_cost,
    simulate_max_token_cap,
)
from src.token_stream_cost import main

SAMPLE_COUNTS = [80, 120, 180, 220, 260, 310, 400, 620, 1200, 2600]


def test_model_lognormal_output_cost_tail_amplification() -> None:
    res = model_lognormal_output_cost(monthly_requests=100_000, median_output_tokens=300, sigma=0.8)
    assert res["plugin_id"] == PLUGIN_ID
    assert res["distribution"]["mean_to_median_multiplier"] > 1.3
    assert res["quantiles"]["p99"]["output_tokens"] > res["quantiles"]["p95"]["output_tokens"]
    assert res["monthly_projection"]["tail_underestimation_usd"] > 0.0
    assert res["monthly_projection"]["sse_framing_overhead_pct"] > 50.0


def test_model_lognormal_zero_sigma_matches_median() -> None:
    res = model_lognormal_output_cost(monthly_requests=10_000, median_output_tokens=200, sigma=0.0)
    assert res["distribution"]["mean_output_tokens"] == pytest.approx(200.0)
    assert res["monthly_projection"]["tail_underestimation_usd"] == 0.0


def test_analyze_empirical_stream_logs_quantiles() -> None:
    res = analyze_empirical_stream_logs(SAMPLE_COUNTS, output_price_per_1m=15.0)
    assert res["sample_count"] == 10
    assert res["quantiles"]["p99"] > res["quantiles"]["p50"]
    assert res["skew_mean_to_p50"] > 1.5
    assert res["top_10pct_token_share_pct"] > 35.0


def test_estimate_abort_refund_savings() -> None:
    res = estimate_abort_refund_savings(
        monthly_requests=500_000,
        avg_full_output_tokens=400,
        abort_rate_pct=20.0,
        avg_abort_progress_pct=30.0,
        inflight_lag_tokens=20.0,
    )
    assert res["tokens_billed_per_abort"] == pytest.approx(140.0)
    assert res["tokens_saved_per_abort"] == pytest.approx(260.0)
    assert res["monthly_savings_usd"] == pytest.approx(390.0)


def test_simulate_max_token_cap_tradeoff() -> None:
    res = simulate_max_token_cap(SAMPLE_COUNTS, candidate_caps=[256, 512, 1024])
    assert len(res["caps"]) == 3
    assert res["caps"][0]["truncation_rate_pct"] > res["caps"][2]["truncation_rate_pct"]
    assert res["caps"][0]["savings_pct"] > res["caps"][2]["savings_pct"]


def test_validation_errors_including_empty_lists() -> None:
    with pytest.raises(ValueError, match="sigma"):
        model_lognormal_output_cost(monthly_requests=100, median_output_tokens=100, sigma=3.0)
    with pytest.raises(ValueError, match="non-empty"):
        analyze_empirical_stream_logs([])
    with pytest.raises(ValueError, match="non-empty"):
        simulate_max_token_cap(SAMPLE_COUNTS, candidate_caps=[])
    with pytest.raises(ValueError, match="abort_rate_pct"):
        estimate_abort_refund_savings(monthly_requests=100, avg_full_output_tokens=100, abort_rate_pct=150.0)
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_abort_full_progress_saves_nothing() -> None:
    res = estimate_abort_refund_savings(
        monthly_requests=1000,
        avg_full_output_tokens=200,
        abort_rate_pct=10.0,
        avg_abort_progress_pct=100.0,
    )
    assert res["monthly_savings_usd"] == 0.0


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("analyze_empirical_stream_logs", {"output_token_counts": SAMPLE_COUNTS})
    assert out["plugin_id"] == PLUGIN_ID
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
