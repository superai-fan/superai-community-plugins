"""Unit tests for superai-oncall-handoff-md."""

from __future__ import annotations

import pytest

from src.oncall_handoff_md import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_carryover_checklist,
    compute_shift_metrics,
    handle_tool_call,
    main,
    render_engineer_handoff_md,
    render_executive_digest_md,
)


def _sample_pages():
    return [
        {"id": "p1", "service": "auth", "severity": "sev1", "off_hours": True, "escalated": True, "ack_minutes": 4},
        {"id": "p2", "service": "auth", "severity": "sev2", "off_hours": True, "false_positive": True, "ack_minutes": 8},
        {"id": "p3", "service": "billing", "severity": "sev3", "off_hours": False, "false_positive": True, "ack_minutes": 12},
        {"id": "p4", "service": "billing", "severity": "sev3", "off_hours": False, "ack_minutes": 6},
        {"id": "p5", "service": "search", "severity": "sev2", "off_hours": True, "ack_minutes": 10},
    ]


def test_compute_shift_metrics_empty():
    m = compute_shift_metrics([])
    assert m["total_pages"] == 0
    assert m["mtta_minutes"] is None
    assert m["fatigue_risk"] == "low"


def test_compute_shift_metrics_rates_and_noise():
    m = compute_shift_metrics(_sample_pages(), fatigue_page_limit=5, off_hours_limit=3)
    assert m["total_pages"] == 5
    assert m["off_hours_pages"] == 3
    assert m["escalated_count"] == 1
    assert m["false_positive_count"] == 2
    assert m["mtta_minutes"] == 8.0
    assert m["fatigue_risk"] == "high"
    assert len(m["fatigue_flags"]) == 3


def test_build_carryover_checklist_sorted_by_priority():
    res = build_carryover_checklist(
        open_incidents=[{"id": "INC-9", "severity": "sev1", "summary": "Elevated 5xx"}],
        active_silences=[{"id": "SIL-2", "scope": "staging", "expires_at": "2026-10-12"}],
        risks=["Planned DB failover Tuesday"],
    )
    assert res["item_count"] == 3
    assert res["p0_count"] == 1
    assert [c["priority"] for c in res["checklist"]] == ["P0", "P1", "P2"]


def test_render_engineer_handoff_md_sections():
    doc = render_engineer_handoff_md(
        week_label="2026-W41",
        outgoing="alice",
        incoming="bob",
        pages=_sample_pages(),
        open_incidents=[{"id": "INC-9", "severity": "sev2", "summary": "Slow queue"}],
    )
    assert "2026-W41" in doc["markdown"]
    assert "`alice`" in doc["markdown"] and "`bob`" in doc["markdown"]
    assert "## Carryover Checklist" in doc["markdown"]


def test_render_engineer_handoff_clean_shift():
    doc = render_engineer_handoff_md("2026-W42", "bob", "carol", [])
    assert "Clean handoff" in doc["markdown"]


def test_render_executive_digest_sla_breach_and_met():
    breach = render_executive_digest_md(
        "2026-W41", "Core SRE", _sample_pages(), sla_target_pct=99.95, observed_availability_pct=99.80
    )
    assert breach["sla_met"] is False
    assert "SLA Breached" in breach["markdown"]

    met = render_executive_digest_md(
        "2026-W42", "Core SRE", [], sla_target_pct=99.9, observed_availability_pct=99.99
    )
    assert met["sla_met"] is True
    assert "SLA Met" in met["markdown"]


def test_validation_errors():
    with pytest.raises(ValueError):
        compute_shift_metrics([], fatigue_page_limit=0)
    with pytest.raises(ValueError):
        render_engineer_handoff_md("", "a", "b", [])
    with pytest.raises(ValueError):
        render_executive_digest_md("W1", "", [])


def test_dispatch_and_cli(capsys):
    assert PLUGIN_ID == "superai-oncall-handoff-md"
    assert len(TOOL_SPEC) == 4
    ok = handle_tool_call("compute_shift_metrics", {"pages": _sample_pages()})
    assert ok["ok"] is True
    assert handle_tool_call("missing", {})["ok"] is False
    assert main(["--list-tools"]) == 0
    assert PLUGIN_ID in capsys.readouterr().out
