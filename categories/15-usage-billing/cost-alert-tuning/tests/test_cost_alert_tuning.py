"""Unit tests for cost-alert-tuning."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    backtest_alert_rule,
    compare_rule_families,
    handle_tool_call,
    recommend_alert_config,
    sweep_optimal_threshold,
)
from src.cost_alert_tuning import main


def _series() -> list[float]:
    return [100, 102, 98, 101, 99, 250, 102, 100, 99, 101, 280, 100]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-cost-alert-tuning"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "backtest_alert_rule",
        "sweep_optimal_threshold",
        "compare_rule_families",
        "recommend_alert_config",
    }


def test_backtest_perfect_percent_jump():
    res = backtest_alert_rule(_series(), labeled_anomalies=[5, 10], rule_type="percent_jump", threshold=80.0)
    assert res["tp"] == 2
    assert res["fp"] == 0
    assert res["fn"] == 0
    assert res["f1"] == pytest.approx(1.0)


def test_backtest_cooldown_suppression():
    series = [100, 200, 420, 100]
    res = backtest_alert_rule(series, labeled_anomalies=[1], rule_type="percent_jump", threshold=50.0, cooldown_steps=1)
    assert res["suppressed_by_cooldown"] == 1
    assert res["triggered_indices"] == [1]


def test_backtest_absolute_and_seasonal():
    abs_res = backtest_alert_rule(_series(), [5, 10], rule_type="absolute_usd", threshold=200.0)
    sea_res = backtest_alert_rule(_series(), [5, 10], rule_type="seasonal_baseline", threshold=80.0)
    assert abs_res["f1"] == pytest.approx(1.0)
    assert sea_res["f1"] == pytest.approx(1.0)


def test_sweep_optimal_threshold():
    res = sweep_optimal_threshold(_series(), [5, 10], rule_type="percent_jump", min_recall=0.9)
    assert res["meets_recall_target"] is True
    assert res["best_metrics"]["f1"] == pytest.approx(1.0)


def test_compare_rule_families():
    res = compare_rule_families(_series(), [5, 10], min_recall=0.8)
    assert len(res["comparison"]) == 4
    assert res["comparison"][0]["f1"] == pytest.approx(1.0)


def test_recommend_alert_config_and_dispatch():
    rec = handle_tool_call("recommend_alert_config", {"series": _series(), "labeled_anomalies": [5, 10]})
    assert rec["alert_config"]["rule_type"] in {"absolute_usd", "percent_jump", "seasonal_baseline", "hybrid_and"}
    assert rec["expected_metrics"]["recall"] >= 0.8


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        backtest_alert_rule([100], [], 50)
    with pytest.raises(ValueError):
        backtest_alert_rule(_series(), [], 50, rule_type="bogus")
    with pytest.raises(ValueError):
        sweep_optimal_threshold(_series(), [], candidate_thresholds=[])
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
