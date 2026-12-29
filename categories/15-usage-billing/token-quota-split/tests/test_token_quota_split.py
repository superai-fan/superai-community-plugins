"""Unit tests for token-quota-split."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    allocate_weighted_quotas,
    audit_quota_starvation,
    handle_tool_call,
    rebalance_pool_plan,
    simulate_burst_borrowing,
)
from src.token_quota_split import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-token-quota-split"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "allocate_weighted_quotas",
        "simulate_burst_borrowing",
        "audit_quota_starvation",
        "rebalance_pool_plan",
    }


def test_allocate_weighted_quotas_exact_sum():
    tenants = [
        {"id": "core", "weight": 3, "floor": 200},
        {"id": "labs", "weight": 1, "floor": 100},
    ]
    res = allocate_weighted_quotas(1000, tenants)
    assert res["over_committed_floors"] is False
    by_id = {a["id"]: a for a in res["allocations"]}
    # Remainder 700 split 3:1 -> 525 and 175
    assert by_id["core"]["allocated_quota"] == pytest.approx(725.0)
    assert by_id["labs"]["allocated_quota"] == pytest.approx(275.0)


def test_allocate_over_committed_floors_scales_safely():
    tenants = [
        {"id": "a", "weight": 1, "floor": 600},
        {"id": "b", "weight": 1, "floor": 600},
    ]
    res = allocate_weighted_quotas(1000, tenants)
    assert res["over_committed_floors"] is True
    assert res["allocated_total"] == pytest.approx(1000.0)


def test_simulate_burst_borrowing_transfers_slack():
    tenants = [
        {"id": "burst", "weight": 1, "floor": 0, "demand": 800},
        {"id": "idle", "weight": 1, "floor": 0, "demand": 100},
    ]
    res = simulate_burst_borrowing(1000, tenants, max_borrow_multiplier=2.0)
    by_id = {t["id"]: t for t in res["tenants"]}
    assert by_id["burst"]["borrowed"] == pytest.approx(300.0)
    assert by_id["burst"]["served"] == pytest.approx(800.0)
    assert res["pool_fulfillment_pct"] == pytest.approx(100.0)


def test_audit_quota_starvation_jain_index():
    tenants = [
        {"id": "vip", "demand": 100, "served": 100},
        {"id": "small", "demand": 100, "served": 40},
    ]
    res = audit_quota_starvation(tenants, starvation_threshold=0.7)
    assert res["starved_count"] == 1
    assert res["starved_tenants"][0]["id"] == "small"
    assert res["jain_fairness_index"] < 0.95


def test_audit_perfect_fairness():
    tenants = [
        {"id": "a", "demand": 50, "served": 50},
        {"id": "b", "demand": 80, "served": 80},
    ]
    res = audit_quota_starvation(tenants)
    assert res["jain_fairness_index"] == pytest.approx(1.0)
    assert res["starved_count"] == 0


def test_rebalance_pool_plan_and_dispatch():
    res = handle_tool_call(
        "rebalance_pool_plan",
        {
            "total_pool": 1000,
            "tenants": [
                {"id": "prod", "observed_demand": 750},
                {"id": "dev", "observed_demand": 250},
            ],
            "min_floor_share_pct": 10.0,
        },
    )
    total = sum(r["recommended_quota"] for r in res["recommendations"])
    assert total == pytest.approx(1000.0)


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        allocate_weighted_quotas(0, [{"id": "a"}])
    with pytest.raises(ValueError):
        allocate_weighted_quotas(100, [])
    with pytest.raises(ValueError):
        audit_quota_starvation([])
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
