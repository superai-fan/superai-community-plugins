"""Unit tests for pager-incident-kit."""

from __future__ import annotations

import json

import pytest

from src.pager_incident_kit import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_incident_timeline,
    calculate_incident_metrics,
    classify_incident,
    generate_postmortem_bundle,
    handle_tool_call,
    main,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-pager-incident-kit"
    names = [tool["name"] for tool in TOOL_SPEC]
    assert names == [
        "classify_incident",
        "build_incident_timeline",
        "calculate_incident_metrics",
        "generate_postmortem_bundle",
    ]


def test_classify_sev1_with_revenue_and_global_scope() -> None:
    res = classify_incident(
        title="Checkout API outage",
        impact_scope="global",
        affected_users_pct=80,
        revenue_impacting=True,
        workaround_available=False,
        service_tier="tier0",
        degraded_regions=["us-east", "eu-west", "ap-south"],
        service_name="checkout-api",
    )
    assert res["severity"] == "SEV1"
    assert res["incident_key"].startswith("INC-")
    assert res["policy"]["status_page_required"] is True
    assert res["runbook_url"].startswith("https://api.example.com/runbooks/checkout-api/sev1")


def test_classify_data_loss_override_forces_sev1() -> None:
    res = classify_incident(
        title="Audit log corruption",
        impact_scope="internal",
        affected_users_pct=1,
        data_loss_risk=True,
        service_tier="tier3",
    )
    assert res["severity"] == "SEV1"
    assert res["hard_override"] is True
    assert res["score"] >= 95


def test_classify_sev4_low_impact_and_invalid_inputs() -> None:
    low = classify_incident(
        title="Minor tooltip alignment issue",
        impact_scope="internal",
        affected_users_pct=0,
        service_tier="tier3",
    )
    assert low["severity"] == "SEV4"
    assert low["policy"]["postmortem_required"] is False

    with pytest.raises(ValueError, match="impact_scope"):
        classify_incident(title="Bad scope", impact_scope="planetary")
    with pytest.raises(ValueError, match="affected_users_pct"):
        classify_incident(title="Bad pct", affected_users_pct=150)


def test_build_timeline_sort_dedup_and_silence_alerts() -> None:
    events = [
        {"timestamp": "2026-06-01T10:30:00Z", "actor": "ic", "message": "Rollback completed"},
        {"timestamp": "2026-06-01T10:00:00Z", "actor": "alertbot", "message": "Pager alert fired for 5xx spike"},
        {"timestamp": "2026-06-01T10:00:00Z", "actor": "alertbot", "message": "Pager alert fired for 5xx spike"},
        {"timestamp": "2026-06-01T10:04:00Z", "actor": "oncall", "message": "Acked and started triage"},
    ]
    tl = build_incident_timeline(events, silence_threshold_minutes=15)
    assert tl["event_count"] == 3
    assert tl["duplicates_removed"] == 1
    assert tl["total_span_minutes"] == 30.0
    assert tl["events"][0]["phase"] == "detection"
    assert tl["events"][1]["phase"] == "triage"
    assert tl["events"][2]["phase"] == "mitigation"
    assert len(tl["silence_alerts"]) == 1
    assert tl["silence_alerts"][0]["gap_minutes"] == 26.0
    assert "| Rollback completed |" in tl["markdown_table"]


def test_calculate_metrics_and_budget_burn() -> None:
    metrics = calculate_incident_metrics(
        started_at="2026-06-01T10:00:00Z",
        detected_at="2026-06-01T10:03:00Z",
        acknowledged_at="2026-06-01T10:07:00Z",
        mitigated_at="2026-06-01T10:25:00Z",
        resolved_at="2026-06-01T10:45:00Z",
        sla_target_pct=99.9,
        window_days=30,
        prior_downtime_minutes=10,
        severity="SEV1",
    )
    assert metrics["mttd_minutes"] == 3.0
    assert metrics["mtta_minutes"] == 4.0
    assert metrics["mttm_minutes"] == 25.0
    assert metrics["mttr_minutes"] == 45.0
    assert metrics["error_budget_minutes"] == 43.2
    assert metrics["cumulative_downtime_minutes"] == 55.0
    assert metrics["budget_breached"] is True
    assert metrics["ack_sla_met"] is True
    assert metrics["resolution_sla_met"] is True


def test_calculate_metrics_rejects_negative_duration() -> None:
    with pytest.raises(ValueError, match="MTTR"):
        calculate_incident_metrics(
            started_at="2026-06-01T12:00:00Z",
            resolved_at="2026-06-01T11:00:00Z",
        )


def test_generate_postmortem_bundle_and_status_page() -> None:
    bundle = generate_postmortem_bundle(
        incident_id="INC-2026-042",
        title="Payment latency spike",
        service_name="payments",
        severity="SEV2",
        status="resolved",
        commander="alice",
        summary="Increased p99 latency after cache misconfiguration.",
        root_cause="TTL lowered accidentally in release 4.8.",
        contributing_factors=["Missing canary guardrail"],
        timeline_events=[
            {"timestamp": "2026-06-02T08:00:00Z", "actor": "bot", "message": "Latency alert triggered"},
            {"timestamp": "2026-06-02T08:20:00Z", "actor": "alice", "message": "Service restored via rollback"},
        ],
        metrics={"mtta_minutes": 3.0, "mttr_minutes": 20.0},
        went_well=["Fast rollback"],
        went_poorly=["No alert on TTL diff"],
        action_items=[{"id": "AI-10", "priority": "P0", "owner": "sre", "task": "Add config schema check", "due": "2026-06-10"}],
    )
    assert bundle["status_page_update"]["url"] == "https://status.example.test/incidents/inc-2026-042"
    assert "[Resolved] Payment latency spike (SEV2)" in bundle["status_page_update"]["text"]
    md = bundle["postmortem_markdown"]
    assert "# Postmortem: INC-2026-042" in md
    assert "Blameless Review" in md
    assert "| AI-10 | P0 | sre | Add config schema check | 2026-06-10 |" in md
    assert bundle["action_item_count"] == 1
    assert bundle["timeline_event_count"] == 2


def test_handle_tool_call_dispatch_and_errors(capsys: pytest.CaptureFixture[str]) -> None:
    dispatched = handle_tool_call(
        "classify_incident",
        {"title": "Queue lag", "impact_scope": "single_region", "affected_users_pct": 12},
    )
    assert dispatched["ok"] is True
    assert dispatched["plugin_id"] == PLUGIN_ID
    assert dispatched["result"]["severity"] in {"SEV2", "SEV3"}

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("does_not_exist", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
