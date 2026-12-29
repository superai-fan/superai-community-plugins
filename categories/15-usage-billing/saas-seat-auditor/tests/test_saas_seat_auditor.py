"""Unit tests for saas-seat-auditor."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_seat_utilization,
    detect_overlapping_tools,
    handle_tool_call,
    model_renewal_savings,
    recommend_tier_downgrades,
)
from src.saas_seat_auditor import main


def _sample_seats() -> list[dict]:
    return [
        {"user": "alice", "app": "workspace", "tier": "enterprise", "monthly_cost_usd": 40, "days_since_login": 1, "active_days_30d": 20, "features_used": ["docs", "chat"]},
        {"user": "bob", "app": "workspace", "tier": "enterprise", "monthly_cost_usd": 40, "days_since_login": 18, "active_days_30d": 3, "features_used": ["docs"]},
        {"user": "carol", "app": "workspace", "tier": "pro", "monthly_cost_usd": 20, "days_since_login": 60, "active_days_30d": 0, "features_used": []},
        {"user": "dave", "app": "workspace", "tier": "pro", "monthly_cost_usd": 20, "days_since_login": None, "active_days_30d": 0, "features_used": []},
        {"user": "eve", "app": "workspace", "tier": "pro", "monthly_cost_usd": 20, "days_since_login": 90, "active_days_30d": 0, "exempt": True},
    ]


def _sample_catalog() -> list[dict]:
    return [
        {"app": "workspace", "name": "viewer", "monthly_cost_usd": 5, "features": ["docs"]},
        {"app": "workspace", "name": "standard", "monthly_cost_usd": 15, "features": ["docs", "chat"]},
        {"app": "workspace", "name": "enterprise", "monthly_cost_usd": 40, "features": ["docs", "chat", "sso", "dlp"]},
    ]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-saas-seat-auditor"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_seat_utilization",
        "recommend_tier_downgrades",
        "detect_overlapping_tools",
        "model_renewal_savings",
    }


def test_audit_seat_utilization_counts_and_exemptions():
    res = audit_seat_utilization(_sample_seats(), dormant_days_threshold=45)
    assert res["status_counts"] == {"active": 1, "light": 1, "dormant": 2, "never_used": 1}
    # eve is exempt, so only carol + dave ($40/mo) are reclaimable.
    assert res["reclaimable_monthly_cost_usd"] == pytest.approx(40.0)
    assert res["reclaimable_annual_cost_usd"] == pytest.approx(480.0)
    assert len(res["reclaim_candidates"]) == 2


def test_recommend_tier_downgrades():
    res = recommend_tier_downgrades(_sample_seats()[:2], _sample_catalog())
    assert res["downgrade_count"] == 2
    by_user = {r["user"]: r for r in res["recommendations"]}
    assert by_user["alice"]["recommended_tier"] == "standard"
    assert by_user["bob"]["recommended_tier"] == "viewer"
    assert res["monthly_savings_usd"] == pytest.approx(60.0)


def test_detect_overlapping_tools_prefers_higher_satisfaction():
    subs = [
        {"name": "meet_a", "capabilities": ["video", "screen_share", "recording"], "annual_cost_usd": 12000, "satisfaction_score": 4.6},
        {"name": "meet_b", "capabilities": ["video", "screen_share"], "annual_cost_usd": 8000, "satisfaction_score": 3.4},
        {"name": "crm_x", "capabilities": ["pipeline", "invoicing"], "annual_cost_usd": 15000, "satisfaction_score": 4.2},
    ]
    res = detect_overlapping_tools(subs, min_overlap_ratio=0.6, migration_cost_factor=0.1)
    assert res["overlap_pairs_count"] == 1
    ov = res["overlaps"][0]
    assert ov["recommended_keep"] == "meet_a"
    assert ov["recommended_retire"] == "meet_b"
    assert ov["net_year1_savings_usd"] == pytest.approx(7200.0)


def test_model_renewal_savings_no_double_counting():
    subs = [
        {"name": "notes_a", "capabilities": ["docs", "wiki"], "annual_cost_usd": 5000, "satisfaction_score": 4.5},
        {"name": "notes_b", "capabilities": ["docs", "wiki"], "annual_cost_usd": 4000, "satisfaction_score": 3.2},
    ]
    res = model_renewal_savings(
        seats=_sample_seats(),
        tier_catalog=_sample_catalog(),
        subscriptions=subs,
        target_negotiation_discount_pct=10.0,
    )
    breakdown = res["savings_breakdown_usd"]
    assert breakdown["dormant_reclaim"] == pytest.approx(480.0)
    assert breakdown["tier_downgrades"] > 0
    assert breakdown["tool_consolidation_net"] > 0
    assert breakdown["renewal_negotiation"] > 0
    assert res["total_annual_savings_usd"] == pytest.approx(sum(breakdown.values()), abs=0.05)


def test_handle_tool_call_dispatch():
    res = handle_tool_call("audit_seat_utilization", {"seats": _sample_seats()})
    assert res["total_seats"] == 5


def test_zero_overlap_edge_case():
    subs = [
        {"name": "design", "capabilities": ["vector", "prototype"], "annual_cost_usd": 3000},
        {"name": "ci", "capabilities": ["builds", "runners"], "annual_cost_usd": 4000},
    ]
    res = detect_overlapping_tools(subs)
    assert res["overlap_pairs_count"] == 0
    assert res["potential_gross_annual_savings_usd"] == 0.0


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        audit_seat_utilization([])
    with pytest.raises(ValueError):
        detect_overlapping_tools([{"name": "only_one", "capabilities": ["a"]}])
    with pytest.raises(ValueError):
        model_renewal_savings(_sample_seats(), target_negotiation_discount_pct=90)
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["plugin_id"] == PLUGIN_ID
