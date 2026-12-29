"""Unit tests for spend-cap-policy."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    evaluate_spend_decision,
    forecast_cap_exhaustion,
    handle_tool_call,
    review_override_request,
    validate_policy_hierarchy,
)
from src.spend_cap_policy import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-spend-cap-policy"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "evaluate_spend_decision",
        "validate_policy_hierarchy",
        "forecast_cap_exhaustion",
        "review_override_request",
    }


def test_evaluate_spend_decision_warn_throttle_block():
    scopes = [
        {"level": "org", "id": "acme", "mtd_spend_usd": 850, "soft_cap_usd": 900, "hard_cap_usd": 1000},
        {"level": "project", "id": "bot", "mtd_spend_usd": 200, "soft_cap_usd": 250, "hard_cap_usd": 300, "daily_spend_usd": 45, "daily_velocity_cap_usd": 50},
    ]
    warn = evaluate_spend_decision(60, [scopes[0]])
    assert warn["decision"] == "allow_with_warning"
    assert warn["allowed"] is True

    throttle = evaluate_spend_decision(10, scopes)
    assert throttle["decision"] == "throttle"
    assert throttle["allowed"] is False

    block = evaluate_spend_decision(200, scopes)
    assert block["decision"] == "block"


def test_active_override_allows_spend():
    scopes = [{"level": "team", "id": "ai", "mtd_spend_usd": 980, "soft_cap_usd": 900, "hard_cap_usd": 1000}]
    overrides = [{"level": "team", "id": "ai", "extra_usd": 200, "expires_on": "2026-12-31"}]
    res = evaluate_spend_decision(50, scopes, active_overrides=overrides, now_date="2026-12-15")
    assert res["decision"] == "allow_with_warning"
    assert res["allowed"] is True
    assert res["scopes"][0]["override_applied_usd"] == pytest.approx(200.0)


def test_expired_override_ignored():
    scopes = [{"level": "team", "id": "ai", "mtd_spend_usd": 980, "hard_cap_usd": 1000}]
    overrides = [{"level": "team", "id": "ai", "extra_usd": 200, "expires_on": "2026-12-01"}]
    res = evaluate_spend_decision(50, scopes, active_overrides=overrides, now_date="2026-12-15")
    assert res["decision"] == "block"


def test_validate_policy_hierarchy_detects_inversions():
    policies = [
        {"id": "org_1", "soft_cap_usd": 900, "hard_cap_usd": 1000},
        {"id": "team_bad", "parent_id": "org_1", "soft_cap_usd": 1200, "hard_cap_usd": 1500},
        {"id": "proj_orphan", "parent_id": "missing_parent", "soft_cap_usd": 100, "hard_cap_usd": 200},
    ]
    res = validate_policy_hierarchy(policies)
    assert res["valid"] is False
    codes = {i["code"] for i in res["issues"]}
    assert "child_exceeds_parent_cap" in codes
    assert "missing_parent" in codes


def test_forecast_cap_exhaustion():
    scopes = [
        {"level": "project", "id": "fast", "mtd_spend_usd": 900, "hard_cap_usd": 1000, "daily_burn_rate_usd": 50},
        {"level": "project", "id": "safe", "mtd_spend_usd": 100, "hard_cap_usd": 1000, "daily_burn_rate_usd": 20},
    ]
    res = forecast_cap_exhaustion(scopes, as_of_date="2026-12-10")
    by_id = {f["id"]: f for f in res["forecasts"]}
    assert by_id["fast"]["status"] == "critical"
    assert by_id["fast"]["runway_days"] == pytest.approx(2.0)
    assert by_id["fast"]["projected_exhaustion_date"] == "2026-12-12"
    assert by_id["safe"]["status"] == "healthy"


def test_review_override_request_and_dispatch():
    low = review_override_request("project", "p1", 1000, 100, 3, "Launch test run")
    high = handle_tool_call(
        "review_override_request",
        {
            "scope_level": "org",
            "scope_id": "acme",
            "current_hard_cap_usd": 10000,
            "requested_extra_usd": 6000,
            "duration_days": 45,
            "justification": "short",
        },
    )
    assert low["risk_tier"] == "low"
    assert high["risk_tier"] == "high"
    assert "vp_engineering" in high["required_approvers"]
    assert len(high["review_notes"]) == 2


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        evaluate_spend_decision(10, [])
    with pytest.raises(ValueError):
        validate_policy_hierarchy([])
    with pytest.raises(ValueError):
        review_override_request("invalid", "x", 100, 10, 1)
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
