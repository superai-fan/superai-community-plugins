"""Unit tests for oncall-load-bal."""

from __future__ import annotations

import json

import pytest

from src.oncall_load_bal import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_team_equity,
    handle_tool_call,
    main,
    reconcile_swap_ledger,
    render_equity_report,
    suggest_holiday_assignments,
)


def _sample_shifts() -> list[dict[str, object]]:
    return [
        {"team": "sre", "responder": "alice", "hours": 48, "night_hours": 16, "is_weekend": True, "is_holiday": True},
        {"team": "sre", "responder": "alice", "hours": 48, "night_hours": 12, "is_weekend": True, "is_holiday": False},
        {"team": "sre", "responder": "bob", "hours": 24, "night_hours": 4, "is_weekend": False, "is_holiday": False},
        {"team": "sre", "responder": "carol", "hours": 16, "night_hours": 0, "is_weekend": False, "is_holiday": False},
    ]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-oncall-load-bal"
    assert [t["name"] for t in TOOL_SPEC] == [
        "audit_team_equity",
        "reconcile_swap_ledger",
        "suggest_holiday_assignments",
        "render_equity_report",
    ]


def test_audit_team_equity_flags_burnout_and_skew() -> None:
    res = audit_team_equity(_sample_shifts(), burnout_point_threshold=150)
    assert res["team_count"] == 1
    assert "sre:alice" in res["burnout_flagged"]
    assert res["teams"][0]["equity_tier"] == "imbalanced"
    assert res["teams"][0]["gini"] >= 0.3


def test_reconcile_swap_ledger_balances() -> None:
    swaps = [
        {"from_responder": "alice", "to_responder": "bob", "points": 24},
        {"from_responder": "bob", "to_responder": "carol", "points": 8},
    ]
    res = reconcile_swap_ledger(swaps)
    assert res["balanced"] is False
    assert res["net_balances"] == {"alice": -24.0, "bob": 16.0, "carol": 8.0}
    assert res["owed_compensation"][0]["responder"] == "bob"


def test_suggest_holiday_assignments_prefers_lowest_burden() -> None:
    res = suggest_holiday_assignments(_sample_shifts(), candidates=["alice", "bob", "carol"], holidays_needed=2)
    assert res["recommended"] == ["carol", "bob"]


def test_render_equity_report_markdown() -> None:
    rep = render_equity_report(_sample_shifts(), swaps=[{"from_responder": "alice", "to_responder": "bob", "points": 12}])
    assert "# Multi-Team On-Call Equity Report" in rep["markdown"]
    assert "Swap Compensation Balances" in rep["markdown"]
    assert "BURN" in rep["markdown"]


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        suggest_holiday_assignments([], candidates=[])
    with pytest.raises(ValueError, match="negative"):
        audit_team_equity([{"responder": "a", "hours": -1}])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("reconcile_swap_ledger", {"swaps": []})
    assert out["ok"] is True
    assert out["result"]["balanced"] is True

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4


def test_balanced_single_swap_zero_net() -> None:
    swaps = [
        {"from_responder": "alice", "to_responder": "bob", "points": 10},
        {"from_responder": "bob", "to_responder": "alice", "points": 10},
    ]
    res = reconcile_swap_ledger(swaps)
    assert res["net_balances"] == {"alice": 0.0, "bob": 0.0}
    assert res["balanced"] is True
