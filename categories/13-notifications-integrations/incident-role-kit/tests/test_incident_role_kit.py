"""Unit tests for superai-incident-role-kit."""

from __future__ import annotations

import pytest

from src.incident_role_kit import (
    PLUGIN_ID,
    TOOL_SPEC,
    assign_roles_from_pool,
    audit_role_roster,
    handle_tool_call,
    main,
    plan_role_handoff,
    render_war_room_md,
)


def _full_sev1():
    return [
        {"role": "ic", "owner": "alice", "backup": "bob"},
        {"role": "ops", "owner": "carol", "backup": "dave"},
        {"role": "comms", "owner": "eve", "backup": "frank"},
        {"role": "scribe", "owner": "grace", "backup": "heidi"},
    ]


def test_audit_role_roster_healthy_sev1():
    res = audit_role_roster("sev1", _full_sev1())
    assert res["ready"] is True
    assert res["readiness_score"] == 100
    assert res["update_cadence_minutes"] == 15


def test_audit_detects_missing_dual_hat_and_self_backup():
    roster = [
        {"role": "ic", "owner": "alice", "backup": "alice"},
        {"role": "ops", "owner": "alice", "backup": ""},
    ]
    res = audit_role_roster("sev1", roster)
    assert res["ready"] is False
    assert set(res["missing_roles"]) == {"comms", "scribe"}
    codes = {i["code"] for i in res["issues"]}
    assert "self_backup" in codes
    assert "dual_hat_overload" in codes
    assert "missing_backup" in codes


def test_assign_roles_from_pool_qualified():
    pool = [
        {"name": "alice", "roles": ["ic"], "available": True},
        {"name": "bob", "roles": ["ops", "ic"], "available": True},
        {"name": "carol", "roles": ["comms"], "available": True},
        {"name": "dave", "roles": ["scribe"], "available": True},
    ]
    res = assign_roles_from_pool("sev1", pool)
    assert res["ready"] is True
    assert res["unfilled_roles"] == []
    by_role = {a["role"]: a["owner"] for a in res["assignments"]}
    assert by_role["ic"] == "alice"
    assert by_role["ops"] == "bob"


def test_assign_roles_unfilled_when_pool_small():
    res = assign_roles_from_pool("sev2", [{"name": "solo", "roles": ["ic"]}])
    assert res["ready"] is False
    assert len(res["unfilled_roles"]) == 2


def test_plan_role_handoff_complete_and_incomplete():
    out = plan_role_handoff(
        "INC-404",
        "sev2",
        outgoing=[{"role": "ic", "owner": "a"}, {"role": "ops", "owner": "b"}, {"role": "comms", "owner": "c"}],
        incoming=[{"role": "ic", "owner": "x"}, {"role": "ops", "owner": "y"}, {"role": "comms", "owner": "c"}],
        open_summary="Rollback in progress",
    )
    assert out["complete"] is True
    assert "Rollback in progress" in out["markdown"]

    inc = plan_role_handoff("INC-405", "sev2", [{"role": "ic", "owner": "a"}], [])
    assert inc["complete"] is False
    assert len(inc["unassigned_incoming"]) == 3


def test_render_war_room_md():
    doc = render_war_room_md("INC-99", "sev1", _full_sev1())
    assert "# War Room: INC-99 (SEV1)" in doc["markdown"]
    assert "READY" in doc["markdown"]
    assert "status.example.test" in doc["markdown"]


def test_validation_errors():
    with pytest.raises(ValueError):
        audit_role_roster("sev99", [])
    with pytest.raises(ValueError):
        assign_roles_from_pool("sev1", [])
    with pytest.raises(ValueError):
        plan_role_handoff("", "sev1", [], [])


def test_dispatch_and_cli(capsys):
    assert PLUGIN_ID == "superai-incident-role-kit"
    assert len(TOOL_SPEC) == 4
    ok = handle_tool_call("audit_role_roster", {"severity": "sev1", "assignments": _full_sev1()})
    assert ok["ok"] is True
    assert handle_tool_call("unknown", {})["ok"] is False
    assert main(["--list-tools"]) == 0
    assert PLUGIN_ID in capsys.readouterr().out
