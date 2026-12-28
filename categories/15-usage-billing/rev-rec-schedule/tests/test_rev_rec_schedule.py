"""Unit tests for rev-rec-schedule."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    apply_contract_cancellation,
    build_contract_schedule,
    consolidate_portfolio_schedule,
    handle_tool_call,
    verify_schedule_reconciliation,
)
from src.rev_rec_schedule import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-rev-rec-schedule"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "build_contract_schedule",
        "consolidate_portfolio_schedule",
        "apply_contract_cancellation",
        "verify_schedule_reconciliation",
    }


def test_equal_month_schedule_exact_reconciliation():
    sched = build_contract_schedule("C-1", 1000.0, "2026-01-01", term_months=12, method="equal_month")
    assert len(sched["schedule"]) == 12
    assert sched["recognized_total_usd"] == pytest.approx(1000.0)
    assert sched["ending_deferred_usd"] == pytest.approx(0.0)


def test_daily_exact_mid_month_start():
    sched = build_contract_schedule("C-2", 12000.0, "2026-01-16", term_months=12, method="daily_exact")
    # Spans 13 calendar months (partial Jan 2026 through partial Jan 2027)
    assert len(sched["schedule"]) == 13
    assert sched["recognized_total_usd"] == pytest.approx(12000.0)
    assert sched["ending_deferred_usd"] == pytest.approx(0.0)


def test_apply_contract_cancellation():
    res = apply_contract_cancellation("C-3", 3650.0, "2026-01-01", "2026-02-01", term_months=12)
    assert res["earned_days"] == 31
    assert res["earned_revenue_usd"] == pytest.approx(310.0)
    assert res["unearned_credit_usd"] == pytest.approx(3340.0)


def test_cancellation_before_start():
    res = apply_contract_cancellation("C-4", 1200.0, "2026-06-01", "2026-05-01", term_months=12)
    assert res["earned_revenue_usd"] == 0.0
    assert res["unearned_credit_usd"] == pytest.approx(1200.0)


def test_consolidate_portfolio_schedule():
    contracts = [
        {"contract_id": "A", "total_value_usd": 12000, "start_date": "2026-01-01", "term_months": 12},
        {"contract_id": "B", "total_value_usd": 6000, "start_date": "2026-03-01", "term_months": 6},
    ]
    res = consolidate_portfolio_schedule(contracts, method="equal_month")
    assert res["contract_count"] == 2
    assert res["recognized_total_usd"] == pytest.approx(18000.0)


def test_verify_schedule_reconciliation_and_dispatch():
    sched = handle_tool_call("build_contract_schedule", {"contract_id": "X", "total_value_usd": 5000, "start_date": "2026-01-01"})
    check = verify_schedule_reconciliation(sched)
    assert check["reconciled"] is True
    assert check["variance_usd"] == 0.0


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        build_contract_schedule("E1", 100, "not-a-date")
    with pytest.raises(ValueError):
        build_contract_schedule("E2", 100, "2026-01-01", method="bogus")
    with pytest.raises(ValueError):
        consolidate_portfolio_schedule([])
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
