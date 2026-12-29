"""Unit tests for saas-net-dollar."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_segment_retention,
    compute_retention_bridge,
    flag_contraction_accounts,
    handle_tool_call,
    project_nrr_compounding,
)
from src.saas_net_dollar import main

SAMPLE_ACCOUNTS = [
    {"account_id": "ent-1", "segment": "enterprise", "start_mrr": "1000.00", "end_mrr": "1400.00"},
    {"account_id": "ent-2", "segment": "enterprise", "start_mrr": "500.00", "end_mrr": "400.00"},
    {"account_id": "smb-1", "segment": "smb", "start_mrr": "500.00", "end_mrr": "0.00"},
    {"account_id": "new-1", "segment": "smb", "start_mrr": "0.00", "end_mrr": "300.00"},
]


def test_compute_retention_bridge_exact_grr_nrr() -> None:
    res = compute_retention_bridge(SAMPLE_ACCOUNTS)
    assert res["plugin_id"] == PLUGIN_ID
    # start=2000, exp=400, cont=100, churn=500, existing_end=1800, new=300
    assert res["starting_mrr"] == "2000.00"
    assert res["expansion_mrr"] == "400.00"
    assert res["contraction_mrr"] == "100.00"
    assert res["churn_mrr"] == "500.00"
    assert res["new_mrr"] == "300.00"
    assert res["grr_pct"] == "70.00"
    assert res["nrr_pct"] == "90.00"
    assert res["logo_retention_pct"] == "66.67"
    assert res["quick_ratio"] == "1.17"
    assert res["retention_grade"] == "at_risk"


def test_analyze_segment_retention_exposes_dispersion() -> None:
    res = analyze_segment_retention(SAMPLE_ACCOUNTS)
    assert res["segment_count"] == 2
    assert res["segments"][0]["segment"] == "enterprise"
    assert res["segments"][0]["nrr_pct"] == "120.00"
    assert res["segments"][0]["retention_grade"] == "elite"


def test_project_nrr_compounding() -> None:
    res = project_nrr_compounding(starting_arr="100000.00", annual_nrr_pct="110.00", years=3)
    assert len(res["projections"]) == 3
    assert res["ending_arr"] == "133100.00"
    assert res["projections"][-1]["multiple_of_start"] == "1.33"


def test_flag_contraction_accounts_ranks_losses() -> None:
    res = flag_contraction_accounts(SAMPLE_ACCOUNTS)
    assert res["flagged_count"] == 2
    assert res["total_lost_mrr"] == "600.00"
    assert res["accounts"][0]["account_id"] == "smb-1"
    assert res["accounts"][0]["kind"] == "churn"
    assert res["accounts"][1]["kind"] == "contraction"


def test_zero_loss_quick_ratio_is_none() -> None:
    res = compute_retention_bridge([{"account_id": "win", "start_mrr": "100", "end_mrr": "150"}])
    assert res["quick_ratio"] is None
    assert res["grr_pct"] == "100.00"
    assert res["nrr_pct"] == "150.00"


def test_only_new_accounts_handles_zero_start() -> None:
    res = compute_retention_bridge([{"account_id": "brand-new", "start_mrr": "0", "end_mrr": "250"}])
    assert res["starting_logos"] == 0
    assert res["new_mrr"] == "250.00"
    assert res["nrr_pct"] == "0.00"


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        compute_retention_bridge([])
    with pytest.raises(ValueError, match="Duplicate"):
        compute_retention_bridge([SAMPLE_ACCOUNTS[0], SAMPLE_ACCOUNTS[0]])
    with pytest.raises(ValueError, match="positive integer"):
        project_nrr_compounding("100", "110", years=0)
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("compute_retention_bridge", {"accounts": SAMPLE_ACCOUNTS})
    assert out["plugin_id"] == PLUGIN_ID
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
