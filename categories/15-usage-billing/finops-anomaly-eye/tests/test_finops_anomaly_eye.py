"""Unit tests for finops-anomaly-eye."""

from __future__ import annotations

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    detect_spend_anomalies,
    diagnose_cost_drivers,
    forecast_month_end_burn,
    generate_finops_report,
    handle_tool_call,
)
from src.finops_anomaly_eye import main


def _make_daily_records(values: list[float], model: str = "standard") -> list[dict]:
    return [
        {
            "timestamp": f"2026-12-{idx + 1:02d}",
            "cost_usd": val,
            "model": model,
            "requests": 100,
            "retries": 2,
            "input_tokens": 50000,
            "output_tokens": 10000,
            "cached_tokens": 20000,
        }
        for idx, val in enumerate(values)
    ]


def test_plugin_metadata_and_spec():
    assert PLUGIN_ID == "superai-finops-anomaly-eye"
    names = [t["name"] for t in TOOL_SPEC]
    assert set(names) == {
        "detect_spend_anomalies",
        "diagnose_cost_drivers",
        "forecast_month_end_burn",
        "generate_finops_report",
    }


def test_detect_spend_spike_ensemble():
    records = _make_daily_records([10.0, 10.5, 9.8, 10.2, 10.1, 9.9, 10.3, 45.0, 10.4])
    res = detect_spend_anomalies(records, method="ensemble", window_size=5)
    assert res["anomaly_count"] == 1
    anomaly = res["anomalies"][0]
    assert anomaly["timestamp"] == "2026-12-08"
    assert anomaly["direction"] == "spike"
    assert res["spike_excess_usd"] > 30.0
    assert len(anomaly["votes"]) >= 2


def test_detect_spend_drop_zscore_and_min_delta():
    records = _make_daily_records([50.0, 51.0, 49.5, 50.5, 50.2, 49.8, 10.0])
    res = detect_spend_anomalies(records, method="zscore", window_size=5, min_delta_usd=20.0)
    assert res["anomaly_count"] == 1
    assert res["anomalies"][0]["direction"] == "drop"

    filtered = detect_spend_anomalies(records, method="zscore", window_size=5, min_delta_usd=100.0)
    assert filtered["anomaly_count"] == 0


def test_detect_mad_and_iqr_on_constant_window():
    records = _make_daily_records([20.0, 20.0, 20.0, 20.0, 20.0, 35.0])
    mad_res = detect_spend_anomalies(records, method="mad", window_size=5)
    iqr_res = detect_spend_anomalies(records, method="iqr", window_size=5)
    assert mad_res["anomaly_count"] == 1
    assert iqr_res["anomaly_count"] == 1


def test_diagnose_retry_loop_tier_drift_and_cache_drop():
    baseline = [
        {
            "cost_usd": 10.0,
            "requests": 100,
            "retries": 2,
            "input_tokens": 40000,
            "output_tokens": 10000,
            "cached_tokens": 20000,
            "model": "mini",
        }
    ]
    target = [
        {
            "cost_usd": 85.0,
            "requests": 100,
            "retries": 25,
            "input_tokens": 80000,
            "output_tokens": 20000,
            "cached_tokens": 4000,
            "model": "frontier",
        }
    ]
    diag = diagnose_cost_drivers(baseline, target)
    drivers = {f["driver"] for f in diag["findings"]}
    assert "retry_loop" in drivers
    assert "tier_drift" in drivers
    assert "token_inflation" in drivers
    assert "cache_degradation" in drivers
    assert diag["cost_delta_usd"] == pytest.approx(75.0)


def test_forecast_month_end_burn_budget_risk():
    daily = [{"date": f"2026-12-{d:02d}", "cost_usd": 100.0 if d <= 5 else 220.0} for d in range(1, 11)]
    res = forecast_month_end_burn(daily, monthly_budget_usd=4000.0, days_in_month=31)
    assert res["remaining_days"] == 21
    assert res["ewma_forecast_usd"] > res["linear_forecast_usd"]
    assert res["budget_assessment"]["risk_level"] in {"high", "critical"}
    assert res["budget_assessment"]["projected_variance_usd"] > 0


def test_generate_finops_report_and_dispatch():
    records = _make_daily_records([12.0, 12.2, 11.8, 12.1, 12.0, 11.9, 12.3, 60.0])
    records[-1]["retries"] = 30
    records[-1]["model"] = "frontier"
    report = handle_tool_call(
        "generate_finops_report",
        {"records": records, "monthly_budget_usd": 500.0, "window_size": 5},
    )
    assert report["anomalies"]["anomaly_count"] == 1
    assert report["forecast"]["budget_assessment"] is not None
    assert len(report["priority_actions"]) >= 1


def test_validation_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        detect_spend_anomalies([])
    with pytest.raises(ValueError):
        detect_spend_anomalies(_make_daily_records([1, 2, 3, 4]), method="invalid")
    with pytest.raises(ValueError):
        handle_tool_call("nonexistent_tool", {})
    with pytest.raises(ValueError):
        forecast_month_end_burn([{"date": "not-a-date", "cost_usd": 10.0}])

    code = main(["--list-tools"])
    assert code == 0
    out = capsys.readouterr().out
    assert "detect_spend_anomalies" in out
