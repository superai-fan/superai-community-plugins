"""Unit tests for storage-tier-sim."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    calculate_early_deletion_penalty,
    compare_retention_policies,
    find_optimal_transition_days,
    handle_tool_call,
    simulate_object_lifecycle,
)
from src.storage_tier_sim import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-storage-tier-sim"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "simulate_object_lifecycle",
        "find_optimal_transition_days",
        "calculate_early_deletion_penalty",
        "compare_retention_policies",
    }


def test_early_deletion_penalty_warm_and_cold():
    pen = calculate_early_deletion_penalty("cold", deleted_gb=1000, days_stored=30)
    assert pen["penalty_applied"] is True
    assert pen["shortfall_days"] == pytest.approx(60.0)
    assert pen["penalty_usd"] > 0

    no_pen = calculate_early_deletion_penalty("warm", deleted_gb=1000, days_stored=45)
    assert no_pen["penalty_applied"] is False
    assert no_pen["penalty_usd"] == 0.0


def test_simulate_object_lifecycle_savings():
    res = simulate_object_lifecycle(cohort_gb=10_000, retention_days=365, hot_to_warm_day=30, warm_to_cold_day=90)
    assert res["tier_days"] == {"hot": 30, "warm": 60, "cold": 275}
    assert res["early_deletion_penalty_usd"] == 0.0
    assert res["savings_vs_hot_usd"] > 0
    assert res["savings_pct"] > 50.0


def test_simulate_object_lifecycle_triggers_penalty():
    res = simulate_object_lifecycle(cohort_gb=1000, retention_days=40, hot_to_warm_day=10, warm_to_cold_day=20)
    assert res["early_deletion_penalty_usd"] > 0


def test_find_optimal_transition_days():
    opt = find_optimal_transition_days(cohort_gb=5000, retention_days=365, cold_reads_per_month_ratio=0.01)
    assert opt["optimal_policy"]["savings_pct"] > 50.0


def test_compare_retention_policies_and_dispatch():
    policies = [
        {"name": "hot_forever", "hot_to_warm_day": 365, "warm_to_cold_day": 365},
        {"name": "aggressive_cold", "hot_to_warm_day": 7, "warm_to_cold_day": 7},
        {"name": "balanced", "hot_to_warm_day": 30, "warm_to_cold_day": 90},
    ]
    res = handle_tool_call(
        "compare_retention_policies",
        {"cohort_gb": 5000, "retention_days": 365, "policies": policies},
    )
    assert res["recommended_policy"] != "hot_forever"
    assert len(res["policies"]) == 3


def test_hot_only_zero_savings():
    res = simulate_object_lifecycle(1000, retention_days=30, hot_to_warm_day=30, warm_to_cold_day=30)
    assert res["savings_vs_hot_usd"] == pytest.approx(0.0)


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        simulate_object_lifecycle(0, 30)
    with pytest.raises(ValueError):
        simulate_object_lifecycle(100, 30, hot_to_warm_day=40, warm_to_cold_day=20)
    with pytest.raises(ValueError):
        calculate_early_deletion_penalty("unknown", 10, 5)
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
