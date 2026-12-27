"""Unit tests for api-cost-diff."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_migration_breakeven,
    diff_price_sheets,
    find_migration_candidates,
    handle_tool_call,
    project_bill_impact,
)
from src.api_cost_diff import main


def _old_sheet() -> dict:
    return {
        "flagship": {"input_per_1m": 5.0, "output_per_1m": 20.0},
        "legacy": {"input_per_1m": 2.0, "output_per_1m": 8.0},
    }


def _new_sheet() -> dict:
    return {
        "flagship": {"input_per_1m": 4.0, "output_per_1m": 16.0},
        "mini": {"input_per_1m": 0.5, "output_per_1m": 2.0},
    }


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-api-cost-diff"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "diff_price_sheets",
        "project_bill_impact",
        "find_migration_candidates",
        "compute_migration_breakeven",
    }


def test_diff_price_sheets_statuses():
    res = diff_price_sheets(_old_sheet(), _new_sheet())
    assert res["status_counts"]["added"] == 1
    assert res["status_counts"]["removed"] == 1
    assert res["status_counts"]["decreased"] == 1


def test_diff_price_sheets_increase_and_unchanged():
    old = {"a": {"input_per_1m": 1.0, "output_per_1m": 2.0}, "b": {"input_per_1m": 3.0, "output_per_1m": 6.0}}
    new = {"a": {"input_per_1m": 1.5, "output_per_1m": 2.0}, "b": {"input_per_1m": 3.0, "output_per_1m": 6.0}}
    res = diff_price_sheets(old, new)
    assert res["status_counts"]["increased"] == 1
    assert res["status_counts"]["unchanged"] == 1


def test_project_bill_impact_tracks_missing_model():
    usage = [
        {"model": "flagship", "input_tokens": 10_000_000, "output_tokens": 2_000_000, "cached_tokens": 2_000_000},
        {"model": "legacy", "input_tokens": 1_000_000, "output_tokens": 500_000},
    ]
    res = project_bill_impact(_old_sheet(), _new_sheet(), usage)
    assert "legacy" in res["missing_in_new_sheet"]
    assert res["monthly_delta_usd"] < 0
    assert res["movers"][0]["model"] == "flagship"


def test_find_migration_candidates():
    sheet = {
        "flagship": {"input_per_1m": 5.0, "output_per_1m": 20.0},
        "mid": {"input_per_1m": 1.5, "output_per_1m": 6.0},
        "mini": {"input_per_1m": 0.3, "output_per_1m": 1.2},
    }
    usage = [{"model": "flagship", "input_tokens": 10_000_000, "output_tokens": 2_000_000}]
    res = find_migration_candidates(sheet, usage, min_savings_pct=20.0)
    assert res["candidates_found"] == 1
    assert res["recommendations"][0]["best_alternative"]["target_model"] == "mini"
    assert res["total_monthly_savings_potential_usd"] > 50.0


def test_compute_migration_breakeven_and_dispatch():
    res = handle_tool_call(
        "compute_migration_breakeven",
        {
            "current_monthly_spend_usd": 10_000.0,
            "savings_pct_on_migrated": 40.0,
            "one_time_migration_cost_usd": 6_000.0,
            "target_payback_months": 3.0,
        },
    )
    assert res["full_migration_payback_months"] == pytest.approx(1.5)
    assert res["required_migration_share_pct"] == pytest.approx(50.0)
    assert res["feasible_within_target"] is True


def test_breakeven_infeasible():
    res = compute_migration_breakeven(1000, 10, 5000, target_payback_months=2.0)
    assert res["feasible_within_target"] is False


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        project_bill_sheet = project_bill_impact(_old_sheet(), _new_sheet(), [])
        assert project_bill_sheet
    with pytest.raises(ValueError):
        find_migration_candidates({}, [{"model": "x"}])
    with pytest.raises(ValueError):
        compute_migration_breakeven(0, 10, 100)
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
