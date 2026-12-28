"""Unit tests for incident-sev-matrix."""

from __future__ import annotations

import json

import pytest

from src.incident_sev_matrix import (
    PLUGIN_ID,
    TOOL_SPEC,
    batch_classify_incidents,
    build_escalation_tree,
    classify_impact_urgency,
    handle_tool_call,
    main,
    render_matrix_markdown,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-incident-sev-matrix"
    assert [t["name"] for t in TOOL_SPEC] == [
        "classify_impact_urgency",
        "build_escalation_tree",
        "batch_classify_incidents",
        "render_matrix_markdown",
    ]


def test_classify_matrix_and_revenue_upgrade() -> None:
    base = classify_impact_urgency(impact="high", urgency="high", title="Checkout slow")
    assert base["severity"] == "SEV2"
    assert base["upgraded"] is False

    rev = classify_impact_urgency(impact="high", urgency="high", title="Checkout broken", revenue_impact=True)
    assert rev["severity"] == "SEV1"
    assert rev["upgraded"] is True
    assert rev["sla_targets"]["ack_minutes"] == 5


def test_security_and_data_loss_override_to_sev1() -> None:
    sec = classify_impact_urgency(impact="low", urgency="low", security_incident=True)
    assert sec["severity"] == "SEV1"
    dl = classify_impact_urgency(impact="low", urgency="medium", data_loss_risk=True)
    assert dl["severity"] == "SEV1"


def test_no_workaround_upgrades_minor_severity() -> None:
    res = classify_impact_urgency(impact="low", urgency="medium", workaround_available=False)
    assert res["base_severity"] == "SEV4"
    assert res["severity"] == "SEV3"


def test_build_escalation_tree() -> None:
    tree = build_escalation_tree("SEV1", team_name="payments")
    assert tree["tier_count"] == 4
    assert tree["steps"][0]["target"] == "payments:primary-oncall"
    assert tree["total_escalation_minutes"] == 60


def test_batch_classify_incidents() -> None:
    res = batch_classify_incidents(
        [
            {"title": "Outage", "impact": "critical", "urgency": "critical"},
            {"title": "Cosmetic", "impact": "low", "urgency": "low"},
            {"title": "Lag", "impact": "medium", "urgency": "high"},
        ]
    )
    assert res["total_incidents"] == 3
    assert res["immediate_page_count"] == 2
    assert res["severity_counts"]["SEV1"] == 1
    assert res["severity_counts"]["SEV2"] == 1
    assert res["severity_counts"]["SEV4"] == 1


def test_render_matrix_markdown() -> None:
    mat = render_matrix_markdown()
    assert mat["matrix_size"] == "4x4"
    assert "SEV1" in mat["markdown"]
    assert "故障影响面与紧急度定级矩阵" in mat["markdown"]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("classify_impact_urgency", {"impact": "medium", "urgency": "medium"})
    assert out["ok"] is True
    assert out["result"]["severity"] == "SEV3"

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    with pytest.raises(ValueError, match="Unsupported impact"):
        classify_impact_urgency("global", "low")

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
