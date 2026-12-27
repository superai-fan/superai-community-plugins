"""Unit tests for escalation-sim-lab."""

from __future__ import annotations

import json

import pytest

from src.escalation_sim_lab import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_paging_load,
    handle_tool_call,
    main,
    recommend_rotation_adjustments,
    score_burnout_risk,
    simulate_escalation_chain,
)


def _sample_pages() -> list[dict[str, object]]:
    return [
        {"responder": "alice", "timestamp": "2026-06-20T23:10:00Z", "actionable": False},
        {"responder": "alice", "timestamp": "2026-06-21T02:30:00Z", "actionable": False},
        {"responder": "alice", "timestamp": "2026-06-21T14:00:00Z", "actionable": True},
        {"responder": "alice", "timestamp": "2026-06-22T01:15:00Z", "actionable": False},
        {"responder": "alice", "timestamp": "2026-06-22T03:00:00Z", "actionable": True},
        {"responder": "bob", "timestamp": "2026-06-23T11:00:00Z", "actionable": True},
    ]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-escalation-sim-lab"
    assert [t["name"] for t in TOOL_SPEC] == [
        "analyze_paging_load",
        "simulate_escalation_chain",
        "score_burnout_risk",
        "recommend_rotation_adjustments",
    ]


def test_analyze_paging_load_quiet_hours_and_gini() -> None:
    res = analyze_paging_load(_sample_pages(), quiet_hours=[22, 8])
    assert res["total_pages"] == 6
    assert res["responder_count"] == 2
    assert res["quiet_hour_pages"] == 4
    assert res["non_actionable_pages"] == 3
    assert res["weekend_pages"] == 3
    assert res["load_gini"] > 0.3
    assert res["responders"][0]["responder"] == "alice"


def test_simulate_escalation_chain_deterministic() -> None:
    tiers = [
        {"name": "primary", "timeout_minutes": 5, "ack_probability": 0.7},
        {"name": "secondary", "timeout_minutes": 10, "ack_probability": 0.9},
        {"name": "manager", "timeout_minutes": 15, "ack_probability": 1.0},
    ]
    r1 = simulate_escalation_chain(tiers, iterations=400, seed=99)
    r2 = simulate_escalation_chain(tiers, iterations=400, seed=99)
    assert r1 == r2
    assert r1["ack_rate_pct"] == 100.0
    assert r1["unacked_drop_rate_pct"] == 0.0
    assert r1["escalation_rate_pct"] > 15.0
    assert r1["p95_ack_minutes"] >= r1["p50_ack_minutes"]


def test_simulate_escalation_chain_validation() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        simulate_escalation_chain([])
    with pytest.raises(ValueError, match="ack_probability"):
        simulate_escalation_chain([{"name": "t1", "ack_probability": 1.5}])


def test_score_burnout_risk_high_vs_healthy() -> None:
    risky = score_burnout_risk(_sample_pages(), quiet_hours=[22, 8], weeks=1.0)
    alice = next(r for r in risky["responders"] if r["responder"] == "alice")
    bob = next(r for r in risky["responders"] if r["responder"] == "bob")
    assert alice["risk_tier"] == "high_risk"
    assert bob["risk_tier"] == "healthy"
    assert alice["burnout_score"] > bob["burnout_score"]


def test_recommend_rotation_adjustments_flags_noise_and_skew() -> None:
    rec = recommend_rotation_adjustments(
        _sample_pages(),
        rotation_size=2,
        quiet_hours=[22, 8],
        weeks=1.0,
        target_off_hours_per_week=1.0,
    )
    cats = {item["category"] for item in rec["recommendations"]}
    assert "noise_reduction" in cats
    assert "follow_the_sun" in cats
    assert "staffing" in cats


def test_quiet_hours_validation() -> None:
    with pytest.raises(ValueError, match="quiet_hours"):
        analyze_paging_load(_sample_pages(), quiet_hours=[25, 8])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("analyze_paging_load", {"pages": _sample_pages()})
    assert out["ok"] is True
    assert out["result"]["total_pages"] == 6

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
