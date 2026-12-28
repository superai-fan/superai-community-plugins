"""Unit tests for price-page-audit."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_tier_coherence,
    audit_tier_margins,
    check_annual_discount_parity,
    handle_tool_call,
    score_pricing_page,
)
from src.price_page_audit import main


def _good_tiers() -> list[dict]:
    return [
        {"name": "starter", "monthly_price_usd": 20, "annual_monthly_equiv_usd": 16, "included_units": 1000},
        {"name": "pro", "monthly_price_usd": 60, "annual_monthly_equiv_usd": 48, "included_units": 4000},
        {"name": "team", "monthly_price_usd": 180, "annual_monthly_equiv_usd": 144, "included_units": 15000},
    ]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-price-page-audit"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_tier_coherence",
        "audit_tier_margins",
        "check_annual_discount_parity",
        "score_pricing_page",
    }


def test_audit_tier_coherence_healthy():
    res = audit_tier_coherence(_good_tiers())
    assert res["coherent"] is True
    assert res["issue_count"] == 0


def test_audit_detects_unit_price_inversion_and_cliff():
    tiers = [
        {"name": "starter", "monthly_price_usd": 10, "included_units": 1000},
        {"name": "pro", "monthly_price_usd": 60, "included_units": 2000},
    ]
    res = audit_tier_coherence(tiers, max_jump_multiplier=4.0)
    assert res["coherent"] is False
    codes = {i["code"] for i in res["issues"]}
    assert "unit_price_inversion" in codes
    assert "steep_price_cliff" in codes


def test_audit_tier_margins_catches_breach():
    res = audit_tier_margins(_good_tiers(), cogs_per_unit_usd=0.005, min_margin_pct=70.0)
    assert res["all_meet_floor"] is False
    assert "team" in res["breaching_tiers"]


def test_check_annual_discount_parity_healthy():
    res = check_annual_discount_parity(_good_tiers())
    assert res["parity_ok"] is True
    assert res["discount_spread_pct"] == pytest.approx(0.0)


def test_check_annual_discount_parity_issues():
    tiers = [
        {"name": "starter", "monthly_price_usd": 20, "annual_monthly_equiv_usd": 22},
        {"name": "pro", "monthly_price_usd": 60, "annual_monthly_equiv_usd": 30},
    ]
    res = check_annual_discount_parity(tiers)
    assert res["parity_ok"] is False
    codes = {i["code"] for i in res["issues"]}
    assert "annual_more_expensive" in codes
    assert "excessive_annual_discount" in codes


def test_score_pricing_page_and_dispatch():
    res = handle_tool_call("score_pricing_page", {"tiers": _good_tiers(), "cogs_per_unit_usd": 0.001})
    assert res["health_score"] == 100
    assert res["grade"] == "A"


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        audit_tier_coherence([{"name": "only_one", "monthly_price_usd": 10}])
    with pytest.raises(ValueError):
        audit_tier_margins([], 0.01)
    with pytest.raises(ValueError):
        check_annual_discount_parity([])
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
