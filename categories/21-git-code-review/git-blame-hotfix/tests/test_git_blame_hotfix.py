"""Unit tests for git_blame_hotfix."""

from __future__ import annotations

import json
import pytest

from src.git_blame_hotfix import (
    PLUGIN_ID,
    TOOL_SPEC,
    assess_revert_safety,
    attribute_incident_commits,
    build_hotfix_brief,
    handle_tool_call,
    main,
    parse_stack_frames,
)

TRACE = """Traceback (most recent call last):
  File "src/app.py", line 10, in handle
  File "src/billing/calc.py", line 42, in total_due
ZeroDivisionError: division by zero
"""

BLAME = [
    {"path": "src/app.py", "start_line": 8, "end_line": 15, "sha": "aaa111", "author": "carol", "age_hours": 120},
    {"path": "src/billing/calc.py", "start_line": 40, "end_line": 48, "sha": "bbb222", "author": "alice", "age_hours": 4, "subject": "refactor tax rounding"},
]


def test_parse_stack_frames_python_and_generic() -> None:
    res = parse_stack_frames(TRACE + "\n    at render (ui/view.tsx:19:5)\n")
    assert res["frame_count"] == 3
    assert res["frames"][1] == {"path": "src/billing/calc.py", "line": 42, "function": "total_due"}
    assert res["frames"][2]["path"] == "ui/view.tsx"


def test_attribute_incident_commits_prefers_recent_deep_exact_hit() -> None:
    res = attribute_incident_commits(TRACE, BLAME)
    assert res["top_suspect_commit"] == "bbb222"
    assert res["primary_hotfix_owner"] == "alice"


def test_attribute_incident_skips_ooo_and_uses_backup() -> None:
    res = attribute_incident_commits(
        TRACE,
        BLAME,
        ooo_authors=["alice", "carol"],
        backup_owners=["oncall-lead"],
    )
    assert res["skipped_ooo"] == ["alice", "carol"]
    assert res["primary_hotfix_owner"] == "oncall-lead"


def test_assess_revert_safety_safe_caution_and_unsafe() -> None:
    safe = assess_revert_safety({"sha": "c1", "files": ["src/ui/badge.py"]}, [])
    assert safe["verdict"] == "safe"
    assert safe["suggested_command"] == "git revert c1"

    caution = assess_revert_safety(
        {"sha": "c2", "files": ["src/ui/badge.py"], "parents": ["p1", "p2"]},
        [{"sha": "c3", "files": ["src/ui/badge.py"]}],
    )
    assert caution["verdict"] == "caution"
    assert caution["suggested_command"] == "git revert -m 1 c2"

    unsafe = assess_revert_safety({"sha": "c4", "files": ["db/migrations/004.sql"]}, [])
    assert unsafe["verdict"] == "unsafe"
    assert unsafe["safe_to_revert"] is False


def test_build_hotfix_brief_markdown() -> None:
    commits = [
        {"sha": "bbb222", "files": ["src/billing/calc.py"]},
        {"sha": "ccc333", "files": ["src/billing/calc.py"]},
    ]
    res = build_hotfix_brief(TRACE, BLAME, commits=commits)
    assert "## Hotfix Triage Brief" in res["markdown"]
    assert "bbb222" in res["markdown"]
    assert "caution" in res["markdown"]


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        parse_stack_frames("   ")
    with pytest.raises(ValueError):
        assess_revert_safety({})
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_generic_go_frame_parsing() -> None:
    res = parse_stack_frames("goroutine 1:\n\tserver/handler.go:88 +0x1a")
    assert res["frame_count"] == 1
    assert res["frames"][0]["line"] == 88


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-git-blame-hotfix"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("parse_stack_frames", {"stack_trace": TRACE})
    assert out["frame_count"] == 2

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
