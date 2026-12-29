"""Unit tests for rpg-loot-balancer plugin."""

from __future__ import annotations

import pytest

from src.rpg_loot_balancer import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_drop_table,
    compute_pity_curve,
    handle_tool_call,
    model_shard_economy,
    simulate_pity_pulls,
)


def _sample_entries() -> list[dict]:
    return [
        {"name": "Herb", "rarity": "common", "weight": 70, "value": 10, "shards": 1},
        {"name": "Steel", "rarity": "rare", "weight": 25, "value": 40, "shards": 5},
        {"name": "Relic", "rarity": "legendary", "weight": 5, "value": 500, "shards": 25},
    ]


def test_analyze_drop_table_probabilities_and_ev() -> None:
    res = analyze_drop_table(_sample_entries())
    assert res["total_weight"] == 100.0
    assert res["expected_value"] == 42.0
    assert res["rarity_distribution"]["legendary"] == 0.05
    assert res["warnings"] == []


def test_analyze_drop_table_warns_zero_weight_and_duplicate() -> None:
    bad = [
        {"name": "Coin", "weight": 10, "value": 1},
        {"name": "Coin", "weight": 0, "value": 1},
    ]
    res = analyze_drop_table(bad)
    assert len(res["warnings"]) == 2


def test_compute_pity_curve_exact_soft_and_hard_pity() -> None:
    curve = compute_pity_curve(base_rate=0.006, soft_pity_start=74, soft_pity_step=0.06, hard_pity=90)
    assert len(curve["curve"]) == 90
    assert curve["curve"][-1]["cdf"] == 1.0
    assert 60.0 <= curve["expected_pulls"] <= 65.0
    assert curve["effective_rate"] > 0.015
    assert curve["rate_lift_factor"] > 2.5


def test_compute_pity_curve_hard_only_matches_truncated_geometric() -> None:
    curve = compute_pity_curve(base_rate=0.5, hard_pity=2)
    # P(1)=0.5, P(2)=0.5 -> E[X] = 1.5
    assert curve["expected_pulls"] == 1.5
    assert curve["median_pull"] == 1
    assert curve["p90_pull"] == 2


def test_simulate_pity_pulls_close_to_theory() -> None:
    sim = simulate_pity_pulls(
        base_rate=0.02,
        soft_pity_start=40,
        soft_pity_step=0.05,
        hard_pity=60,
        trials=3000,
        seed=123,
    )
    assert abs(sim["mean_delta"]) < 1.5
    assert sim["empirical_p99"] <= 60


def test_model_shard_economy_projects_crafting() -> None:
    econ = model_shard_economy(_sample_entries(), craft_cost_shards=160, pull_cost_currency=100)
    # Expected shards = 0.7*1 + 0.25*5 + 0.05*25 = 0.7 + 1.25 + 1.25 = 3.2
    assert econ["expected_shards_per_pull"] == 3.2
    assert econ["avg_pulls_to_craft"] == 50.0
    assert econ["avg_currency_to_craft"] == 5000.0


def test_shard_economy_handles_zero_shards() -> None:
    econ = model_shard_economy([{"name": "Rock", "weight": 1, "value": 5}], craft_cost_shards=100)
    assert econ["avg_pulls_to_craft"] is None


def test_handle_tool_call_and_errors() -> None:
    assert PLUGIN_ID == "superai-rpg-loot-balancer"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("compute_pity_curve", {"base_rate": 0.1, "hard_pity": 10})
    assert out["hard_pity"] == 10
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    with pytest.raises(ValueError, match="base_rate"):
        compute_pity_curve(0.0, 10)
    with pytest.raises(ValueError, match="cannot be empty"):
        analyze_drop_table([])
    with pytest.raises(ValueError, match="weight"):
        analyze_drop_table([{"name": "Bad", "weight": -1}])
