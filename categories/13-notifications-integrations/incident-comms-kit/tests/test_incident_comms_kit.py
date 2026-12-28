"""Unit tests for incident-comms-kit."""

from __future__ import annotations

import json

import pytest

from src.incident_comms_kit import (
    PLUGIN_ID,
    TOOL_SPEC,
    compose_stakeholder_updates,
    handle_tool_call,
    main,
    plan_comms_cadence,
    strip_internal_jargon,
    summarize_comms_timeline,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-incident-comms-kit"
    assert [t["name"] for t in TOOL_SPEC] == [
        "strip_internal_jargon",
        "compose_stakeholder_updates",
        "plan_comms_cadence",
        "summarize_comms_timeline",
    ]


def test_strip_internal_jargon_replaces_sre_terms() -> None:
    res = strip_internal_jargon("k8s pod OOMKilled triggered 5xx spikes before rollback")
    assert "memory exhaustion" in res["cleaned"]
    assert "cloud runtime" in res["cleaned"]
    assert "server errors" in res["cleaned"]
    assert res["replacement_count"] >= 4


def test_compose_stakeholder_updates_all_four_audiences() -> None:
    res = compose_stakeholder_updates(
        incident_id="INC-701",
        title="Checkout slowdown",
        severity="SEV1",
        status="identified",
        service_name="checkout",
        technical_notes="k8s pod OOMKilled causing 5xx errors",
        data_exposure=False,
        eta_minutes=20,
    )
    assert res["legal_escalation_required"] is True
    assert set(res["updates"].keys()) == {"customer", "executive", "engineering", "legal"}
    assert "OOMKilled" in res["updates"]["engineering"]
    assert "OOMKilled" not in res["updates"]["executive"]
    assert "https://status.example.test/incidents/inc-701" in res["updates"]["customer"]


def test_compose_rejects_bad_scheme_and_severity() -> None:
    with pytest.raises(ValueError, match="scheme"):
        compose_stakeholder_updates("INC-1", "Bad", status_page_url="ftp://status.example.test")
    with pytest.raises(ValueError, match="severity"):
        compose_stakeholder_updates("INC-1", "Bad", severity="SEV9")


def test_plan_comms_cadence_sev1_and_sev3() -> None:
    s1 = plan_comms_cadence("2026-06-29T10:00:00Z", severity="SEV1", duration_minutes=60)
    assert s1["interval_minutes"] == 15
    assert s1["scheduled_update_count"] == 4
    assert s1["schedule"][0]["timestamp"] == "2026-06-29T10:10:00Z"

    s3 = plan_comms_cadence("2026-06-29T10:00:00Z", severity="SEV3", duration_minutes=120)
    assert s3["scheduled_update_count"] == 1


def test_summarize_comms_timeline_sorts_and_truncates() -> None:
    updates = [
        {"timestamp": "2026-06-29T10:30:00Z", "status": "resolved", "message": "Rollback completed"},
        {"timestamp": "2026-06-29T10:00:00Z", "status": "investigating", "message": "Investigating 5xx"},
    ]
    res = summarize_comms_timeline(updates, max_chars=400)
    assert res["update_count"] == 2
    assert res["span_minutes"] == 30.0
    assert res["truncated"] is False
    assert res["status_transitions"][0].startswith("INVESTIGATING@")

    tight = summarize_comms_timeline(updates, max_chars=80)
    assert tight["truncated"] is True


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="duration_minutes"):
        plan_comms_cadence("2026-06-29T10:00:00Z", duration_minutes=5)
    with pytest.raises(ValueError, match="max_chars"):
        summarize_comms_timeline([], max_chars=20)


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("strip_internal_jargon", {"text": "5xx after deadlock"})
    assert out["ok"] is True
    assert "database contention" in out["result"]["cleaned"]

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
