"""Unit tests for meeting-min-forge plugin."""

from __future__ import annotations

import json

import pytest

from src.meeting_min_forge import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_action_items,
    build_followup_reminders,
    handle_tool_call,
    main,
    parse_meeting_notes,
    render_minutes_markdown,
)

SAMPLE_NOTES = """Meeting: Q4 Launch Readiness
Date: 2026-12-26
Attendees: Alice, Bob, Carol

Decision: Freeze feature branch on Monday.
决议：保留双语错误提示文案。

- [ ] @alice Finalize rollback playbook due 2026-12-20
- [ ] @bob Run load test due 2026-12-30
- [x] @carol Publish release notes draft due 2026-12-24
Action: Confirm telemetry retention policy

Open Question: Do we need extra EU capacity?
Risk: Upstream queue migration pending sign-off.
"""


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-meeting-min-forge"
    assert {t["name"] for t in TOOL_SPEC} == {
        "parse_meeting_notes",
        "audit_action_items",
        "render_minutes_markdown",
        "build_followup_reminders",
    }


def test_parse_meeting_notes_bilingual() -> None:
    parsed = parse_meeting_notes(SAMPLE_NOTES)
    assert parsed["title"] == "Q4 Launch Readiness"
    assert parsed["date"] == "2026-12-26"
    assert parsed["attendees"] == ["Alice", "Bob", "Carol"]
    assert parsed["decision_count"] == 2
    assert parsed["action_count"] == 4
    assert parsed["question_count"] == 1
    assert len(parsed["risks"]) == 1


def test_audit_action_items_flags_ownerless_undated_overdue() -> None:
    res = audit_action_items(SAMPLE_NOTES, reference_date="2026-12-26")
    assert res["healthy"] is False
    assert res["open_action_count"] == 3
    assert res["overdue_ids"] == ["ACT-001"]
    assert res["ownerless_ids"] == ["ACT-004"]
    assert res["undated_ids"] == ["ACT-004"]


def test_audit_action_items_healthy_when_all_assigned_and_future() -> None:
    clean = "Date: 2026-12-26\n- [ ] @alice Ship doc due 2026-12-31"
    res = audit_action_items(clean, reference_date="2026-12-26")
    assert res["healthy"] is True


def test_render_minutes_markdown() -> None:
    out = render_minutes_markdown(SAMPLE_NOTES, reference_date="2026-12-26")
    md = out["markdown"]
    assert "# Q4 Launch Readiness" in md
    assert "## Decisions / 决议" in md
    assert "`OVERDUE`" in md
    assert "**UNASSIGNED**" in md


def test_build_followup_reminders_groups_open_only() -> None:
    rem = build_followup_reminders(SAMPLE_NOTES, reference_date="2026-12-26")
    assert rem["total_open"] == 3
    owners = {r["owner"] for r in rem["reminders"]}
    assert owners == {"alice", "bob", "UNASSIGNED"}
    assert "carol" not in owners


def test_parse_invalid_input_raises() -> None:
    with pytest.raises(ValueError, match="must be a string"):
        parse_meeting_notes(None)  # type: ignore[arg-type]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("audit_action_items", {"notes": SAMPLE_NOTES, "reference_date": "2026-12-26"})
    assert out["overdue_ids"] == ["ACT-001"]
