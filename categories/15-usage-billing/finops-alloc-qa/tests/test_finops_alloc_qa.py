"""Unit tests for finops-alloc-qa."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_tag_coverage,
    handle_tool_call,
    rank_unallocated_services,
    score_allocation_trend,
    suggest_default_allocations,
)
from src.finops_alloc_qa import main

SAMPLE_LINES = [
    {"id": "1", "service": "compute", "account_id": "acc-1", "cost_usd": 600.0, "tags": {"owner": "core", "cost_center": "eng", "env": "prod"}},
    {"id": "2", "service": "gpu", "account_id": "acc-2", "cost_usd": 200.0, "tags": {"owner": "ai", "cost_center": "labs", "env": "prod"}},
    {"id": "3", "service": "storage", "account_id": "acc-1", "cost_usd": 150.0, "tags": {"owner": "unknown", "env": "dev"}},
    {"id": "4", "service": "network", "account_id": "acc-2", "cost_usd": 50.0, "tags": {}},
]


def test_audit_tag_coverage_weighted_and_maturity() -> None:
    res = audit_tag_coverage(SAMPLE_LINES)
    assert res["plugin_id"] == PLUGIN_ID
    assert res["dollar_coverage_pct"] == pytest.approx(80.0)
    assert res["count_coverage_pct"] == pytest.approx(50.0)
    assert res["unallocated_spend_usd"] == pytest.approx(200.0)
    assert res["finops_maturity"] == "walk"


def test_rank_unallocated_services_orders_desc() -> None:
    res = rank_unallocated_services(SAMPLE_LINES, group_by="service")
    assert res["total_unallocated_usd"] == pytest.approx(200.0)
    assert res["offenders"][0]["key"] == "storage"
    assert "owner" in res["offenders"][0]["missing_tags"]
    assert "cost_center" in res["offenders"][0]["missing_tags"]


def test_suggest_default_allocations_reconciles() -> None:
    res = suggest_default_allocations(SAMPLE_LINES, allocation_tag="cost_center")
    assert res["direct_total_usd"] == pytest.approx(800.0)
    assert res["unallocated_pool_usd"] == pytest.approx(200.0)
    tot = sum(a["reconciled_total_usd"] for a in res["allocations"])
    assert tot == pytest.approx(1000.0)
    assert res["allocations"][0]["cost_center"] == "eng"
    assert res["allocations"][0]["absorbed_shared_usd"] == pytest.approx(150.0)


def test_score_allocation_trend_eta() -> None:
    res = score_allocation_trend(
        [
            {"period": "M1", "dollar_coverage_pct": 60.0},
            {"period": "M2", "dollar_coverage_pct": 70.0},
            {"period": "M3", "dollar_coverage_pct": 80.0},
        ],
        target_coverage_pct=90.0,
    )
    assert res["net_change_pp"] == pytest.approx(20.0)
    assert res["avg_change_per_period_pp"] == pytest.approx(10.0)
    assert res["estimated_periods_to_target"] == 1


def test_fully_tagged_gets_run_maturity() -> None:
    res = audit_tag_coverage(SAMPLE_LINES[:2])
    assert res["dollar_coverage_pct"] == 100.0
    assert res["finops_maturity"] == "run"


def test_stalled_trend_returns_none_eta() -> None:
    res = score_allocation_trend(
        [{"period": "M1", "dollar_coverage_pct": 65.0}, {"period": "M2", "dollar_coverage_pct": 65.0}],
        target_coverage_pct=90.0,
    )
    assert res["estimated_periods_to_target"] is None


def test_validation_errors_including_empty_lists() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        audit_tag_coverage([])
    with pytest.raises(ValueError, match="non-empty"):
        audit_tag_coverage(SAMPLE_LINES, required_tags=[])
    with pytest.raises(ValueError, match="group_by"):
        rank_unallocated_services(SAMPLE_LINES, group_by="invalid")
    with pytest.raises(ValueError, match="non-empty"):
        score_allocation_trend([])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("audit_tag_coverage", {"line_items": SAMPLE_LINES})
    assert out["plugin_id"] == PLUGIN_ID
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
