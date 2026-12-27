"""Unit tests for superai-alert-slo-mapper."""

from __future__ import annotations

import pytest

from src.alert_slo_mapper import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_burn_rate_tiers,
    handle_tool_call,
    map_service_coverage,
    prioritize_coverage_gaps,
    render_coverage_report,
)


def _sample_catalog():
    services = [
        {
            "id": "auth-api",
            "tier": "tier0",
            "owner": "identity",
            "runbook_url": "https://status.example.test/runbooks/auth",
        },
        {"id": "billing-api", "tier": "tier1", "owner": "payments"},
        {"id": "digest-worker", "tier": "tier2", "owner": ""},
    ]
    slos = [
        {"id": "auth-avail", "service_id": "auth-api", "sli": "availability", "target_pct": 99.95},
        {"id": "ghost-slo", "service_id": "legacy-svc", "sli": "latency", "target_pct": 99.5},
    ]
    alerts = [
        {"id": "a-fast", "service_id": "auth-api", "slo_id": "auth-avail", "severity": "page", "burn_tier": "fast"},
        {"id": "a-slow", "service_id": "auth-api", "slo_id": "auth-avail", "severity": "page", "burn_tier": "slow"},
        {"id": "a-tkt", "service_id": "auth-api", "slo_id": "auth-avail", "severity": "ticket", "burn_tier": "ticket"},
        {"id": "a-orphan", "service_id": "deleted-svc", "slo_id": "missing-slo", "severity": "warn", "burn_tier": "fast"},
        {"id": "a-dangling", "service_id": "billing-api", "slo_id": "no-such-slo", "severity": "ticket", "burn_tier": "ticket"},
    ]
    return services, slos, alerts


def test_map_service_coverage_identifies_orphans_and_critical_gaps():
    services, slos, alerts = _sample_catalog()
    res = map_service_coverage(services, slos, alerts)
    assert res["total_services"] == 3
    assert res["fully_covered_services"] == 1
    assert res["coverage_pct"] == 33.33
    assert res["unmonitored_critical"] == ["billing-api"]
    assert res["orphan_alerts"][0]["id"] == "a-orphan"
    assert res["orphan_slos"][0]["id"] == "ghost-slo"
    assert res["dangling_slo_alerts"][0]["id"] == "a-dangling"


def test_tier_aliases_normalized_properly():
    res = map_service_coverage(
        services=[{"id": "edge-gw", "tier": "p0", "owner": "netops"}],
        slos=[{"id": "edge-slo", "service_id": "edge-gw", "target_pct": 99.99}],
        alerts=[{"id": "edge-page", "service_id": "edge-gw", "slo_id": "edge-slo", "severity": "page", "burn_tier": "fast"}],
    )
    assert res["services"][0]["tier"] == "tier0"
    assert res["services"][0]["status"] == "covered"


def test_audit_burn_rate_tiers_full_and_missing():
    services, slos, alerts = _sample_catalog()
    res = audit_burn_rate_tiers(services, slos, alerts)
    by_id = {f["slo_id"]: f for f in res["findings"]}
    assert by_id["auth-avail"]["compliant"] is True
    assert by_id["ghost-slo"]["compliant"] is False
    assert "ticket" in by_id["ghost-slo"]["missing_burn_tiers"]


def test_audit_burn_rate_tiers_tier0_missing_ticket():
    res = audit_burn_rate_tiers(
        services=[{"id": "core-db", "tier": "tier0", "owner": "data"}],
        slos=[{"id": "db-avail", "service_id": "core-db", "target_pct": 99.99}],
        alerts=[{"id": "db-fast", "service_id": "core-db", "slo_id": "db-avail", "severity": "page", "burn_tier": "fast"}],
    )
    finding = res["findings"][0]
    assert finding["compliant"] is False
    assert finding["missing_burn_tiers"] == ["slow", "ticket"]


def test_prioritize_coverage_gaps_ranks_critical_first():
    services, slos, alerts = _sample_catalog()
    res = prioritize_coverage_gaps(services, slos, alerts, top_n=5)
    assert len(res["top_gaps"]) == 5
    scores = [g["risk_score"] for g in res["top_gaps"]]
    assert scores == sorted(scores, reverse=True)
    assert res["top_gaps"][0]["service_id"] == "billing-api"
    assert res["top_gaps"][0]["type"] == "missing_slo"


def test_render_coverage_report_contains_matrix_and_gaps():
    services, slos, alerts = _sample_catalog()
    report = render_coverage_report(services, slos, alerts, title="Q4 Audit", top_n=4)
    assert "# Q4 Audit" in report["markdown"]
    assert "| auth-api | tier0 | identity |" in report["markdown"]
    assert "Top Remediation Gaps" in report["markdown"]
    assert report["total_gaps"] >= 4


def test_validation_rejects_bad_inputs():
    with pytest.raises(ValueError):
        map_service_coverage([], [], [])
    with pytest.raises(ValueError):
        map_service_coverage(
            [{"id": "s1", "tier": "tier1"}],
            [{"id": "o1", "service_id": "s1", "target_pct": 100.0}],
            [],
        )
    with pytest.raises(ValueError):
        prioritize_coverage_gaps([{"id": "s1"}], [], [], top_n=0)


def test_dispatch_and_tool_spec():
    assert PLUGIN_ID == "superai-alert-slo-mapper"
    assert len(TOOL_SPEC) == 4
    services, slos, alerts = _sample_catalog()
    ok = handle_tool_call("map_service_coverage", {"services": services, "slos": slos, "alerts": alerts})
    assert ok["ok"] is True
    assert ok["result"]["total_services"] == 3
    err = handle_tool_call("missing_tool", {})
    assert err["ok"] is False
