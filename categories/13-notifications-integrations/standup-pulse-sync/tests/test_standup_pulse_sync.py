"""Unit tests for standup-pulse-sync."""

from __future__ import annotations

import json

import pytest

from src.standup_pulse_sync import (
    PLUGIN_ID,
    TOOL_SPEC,
    detect_recurring_blockers,
    generate_weekly_rollup,
    handle_tool_call,
    main,
    parse_standup_updates,
    score_team_velocity_and_risk,
)


def _sample_updates() -> list[dict[str, object]]:
    return [
        {
            "member": "alice",
            "date": "2026-06-15",
            "text": (
                "Yesterday: Merged API-101 for O1-KR1\n"
                "Today: Implement retry logic in API-102\n"
                "Blockers: Waiting on staging cluster quota approval\n"
                "Mood: amber"
            ),
        },
        {
            "member": "bob",
            "date": "2026-06-16",
            "yesterday": ["Reviewed API-101", "Closed WEB-204"],
            "today": ["Deploy #305 under O1-KR2"],
            "blockers": ["Staging cluster quota approval delayed"],
            "mood": "at_risk",
        },
        {
            "member": "carol",
            "date": "2026-06-17",
            "yesterday": ["Updated O2-KR1 telemetry dashboard"],
            "today": ["Finish alerts on API-102"],
            "blockers": ["None"],
            "mood": "green",
        },
    ]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-standup-pulse-sync"
    assert [t["name"] for t in TOOL_SPEC] == [
        "parse_standup_updates",
        "detect_recurring_blockers",
        "score_team_velocity_and_risk",
        "generate_weekly_rollup",
    ]


def test_parse_standup_updates_bilingual_and_extraction() -> None:
    updates = _sample_updates() + [
        {
            "member": "diana",
            "date": "2026-06-17",
            "text": "昨日: 完成 OPS-12\n今日: 跟进 O2-KR1\n阻塞: 暂无",
        }
    ]
    parsed = parse_standup_updates(updates)
    assert parsed["entry_count"] == 4
    assert parsed["member_count"] == 4
    assert "API-101" in parsed["unique_tickets"]
    assert "ISSUE-305" in parsed["unique_tickets"]
    assert "OPS-12" in parsed["unique_tickets"]
    assert "O1-KR1" in parsed["unique_okrs"]
    assert "O2-KR1" in parsed["unique_okrs"]
    assert parsed["total_blockers"] == 2


def test_parse_standup_rejects_bad_date_and_missing_member() -> None:
    with pytest.raises(ValueError, match="missing member"):
        parse_standup_updates([{"date": "2026-06-15", "text": "Today: work"}])
    with pytest.raises(ValueError, match="Invalid standup date"):
        parse_standup_updates([{"member": "alice", "date": "not-a-date", "text": "Today: work"}])


def test_detect_recurring_blockers_clusters_similar_items() -> None:
    res = detect_recurring_blockers(_sample_updates(), similarity_threshold=0.4)
    assert res["total_blocker_mentions"] == 2
    assert res["cluster_count"] == 1
    assert res["recurring_count"] == 1
    cluster = res["clusters"][0]
    assert cluster["is_recurring"] is True
    assert cluster["severity"] == "medium"
    assert cluster["members"] == ["alice", "bob"]


def test_detect_recurring_blockers_threshold_validation() -> None:
    with pytest.raises(ValueError, match="similarity_threshold"):
        detect_recurring_blockers(_sample_updates(), similarity_threshold=0.05)


def test_score_velocity_and_risk_healthy_vs_at_risk() -> None:
    risky = score_team_velocity_and_risk(
        _sample_updates(),
        planned_tickets=10,
        completed_tickets=4,
        carried_over_tickets=4,
    )
    assert risky["health_status"] == "red"
    assert risky["risk_score"] >= 60
    assert risky["completion_rate_pct"] == 40.0
    assert risky["carry_over_rate_pct"] == 40.0

    healthy_updates = [
        {"member": "alice", "date": "2026-06-15", "yesterday": ["API-1"], "today": ["O1-KR1 work"], "blockers": [], "mood": "great"},
    ]
    healthy = score_team_velocity_and_risk(
        healthy_updates,
        planned_tickets=5,
        completed_tickets=5,
        carried_over_tickets=0,
    )
    assert healthy["health_status"] == "green"
    assert healthy["risk_score"] == 0


def test_generate_weekly_rollup_cross_links_tickets_and_okrs() -> None:
    rollup = generate_weekly_rollup(
        updates=_sample_updates(),
        team_name="Notifications Team",
        week_label="2026-W24",
        planned_tickets=8,
        completed_tickets=6,
        carried_over_tickets=1,
    )
    assert rollup["recurring_blockers"] == 1
    assert rollup["ticket_links"]["API-101"] == "https://tracker.example.test/issues/API-101"
    assert "API-101" in rollup["okr_ticket_map"]["O1-KR1"]
    md = rollup["markdown_report"]
    assert "# Weekly Pulse Rollup: Notifications Team (2026-W24)" in md
    assert "BLK-01" in md
    assert "[API-101](https://tracker.example.test/issues/API-101)" in md


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("detect_recurring_blockers", {"updates": _sample_updates()})
    assert out["ok"] is True
    assert out["result"]["recurring_count"] == 1

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})

    rc = main(["--list-tools"])
    assert rc == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    assert len(spec["tools"]) == 4
