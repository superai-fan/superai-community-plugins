"""Unit tests for saas-overage-sim."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_overage_policies,
    flag_bill_shock_accounts,
    handle_tool_call,
    simulate_overage_policy,
    sweep_grace_allowance,
)
from src.saas_overage_sim import main

SAMPLE_ACCOUNTS = [
    {"account_id": "quiet", "base_fee_usd": 100.0, "included_units": 1000, "actual_units": 600},
    {"account_id": "border", "base_fee_usd": 100.0, "included_units": 1000, "actual_units": 1100},
    {"account_id": "spike", "base_fee_usd": 100.0, "included_units": 1000, "actual_units": 2200},
    {"account_id": "whale", "base_fee_usd": 200.0, "included_units": 2000, "actual_units": 6000, "upgrade_plan_fee_usd": 450.0},
]


def test_simulate_overage_policy_strict_vs_grace() -> None:
    strict = simulate_overage_policy(SAMPLE_ACCOUNTS, policy_mode="strict_overage", overage_unit_price_usd=0.12)
    grace = simulate_overage_policy(SAMPLE_ACCOUNTS, policy_mode="grace_buffer", overage_unit_price_usd=0.12, grace_allowance_pct=15.0)
    assert strict["plugin_id"] == PLUGIN_ID
    assert strict["overage_accounts"] == 3
    assert grace["waived_grace_usd"] > 0.0
    assert grace["overage_revenue_usd"] < strict["overage_revenue_usd"]


def test_simulate_hard_cap_limits_cogs() -> None:
    strict = simulate_overage_policy(SAMPLE_ACCOUNTS, policy_mode="strict_overage", unit_cogs_usd=0.05)
    capped = simulate_overage_policy(SAMPLE_ACCOUNTS, policy_mode="hard_cap", unit_cogs_usd=0.05)
    assert capped["overage_revenue_usd"] == 0.0
    assert capped["shock_accounts"] == 0
    assert capped["total_cogs_usd"] < strict["total_cogs_usd"]


def test_simulate_soft_cap_upgrade_lift() -> None:
    res = simulate_overage_policy(SAMPLE_ACCOUNTS, policy_mode="soft_cap_upgrade", soft_cap_conversion_pct=50.0)
    assert res["upgrade_lift_usd"] > 0.0
    assert res["gross_revenue_usd"] > res["base_mrr_usd"]


def test_compare_overage_policies_returns_all_four() -> None:
    res = compare_overage_policies(SAMPLE_ACCOUNTS)
    assert len(res["policies"]) == 4
    assert {p["policy_mode"] for p in res["policies"]} == {
        "strict_overage", "soft_cap_upgrade", "hard_cap", "grace_buffer"
    }
    assert res["winners"]["lowest_bill_shock"] == "hard_cap"


def test_sweep_grace_allowance_finds_best() -> None:
    res = sweep_grace_allowance(SAMPLE_ACCOUNTS, allowance_pcts=[0.0, 10.0, 25.0, 50.0])
    assert len(res["sweep"]) == 4
    assert res["recommended_grace_pct"] in {0.0, 10.0, 25.0, 50.0}
    assert res["sweep"][-1]["waived_grace_usd"] >= res["sweep"][0]["waived_grace_usd"]


def test_flag_bill_shock_accounts_prioritizes_highest_multiple() -> None:
    res = flag_bill_shock_accounts(SAMPLE_ACCOUNTS, overage_unit_price_usd=0.12, bill_shock_ratio=1.5)
    assert res["flagged_count"] == 2
    assert res["accounts"][0]["account_id"] == "whale"
    assert res["accounts"][0]["recommended_action"] == "offer_tier_upgrade_with_retro_credit"


def test_validation_errors_including_empty_allowance() -> None:
    with pytest.raises(ValueError, match="policy_mode"):
        simulate_overage_policy(SAMPLE_ACCOUNTS, policy_mode="bad")
    with pytest.raises(ValueError, match="non-empty"):
        simulate_overage_policy([])
    with pytest.raises(ValueError, match="Duplicate"):
        simulate_overage_policy([SAMPLE_ACCOUNTS[0], SAMPLE_ACCOUNTS[0]])
    with pytest.raises(ValueError, match="non-empty"):
        sweep_grace_allowance(SAMPLE_ACCOUNTS, allowance_pcts=[])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("flag_bill_shock_accounts", {"accounts": SAMPLE_ACCOUNTS})
    assert out["plugin_id"] == PLUGIN_ID
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
