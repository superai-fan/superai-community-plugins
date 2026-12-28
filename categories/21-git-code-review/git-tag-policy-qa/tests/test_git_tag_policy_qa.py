"""Unit tests for git_tag_policy_qa."""

from __future__ import annotations

import json
import pytest

from src.git_tag_policy_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_tag_history,
    check_release_branch_parity,
    detect_version_gaps,
    handle_tool_call,
    main,
    render_tag_qa_report,
)

GOOD_TAGS = [
    {"name": "v1.0.0", "annotated": True, "signed": True, "has_notes": True, "branch": "main"},
    {"name": "v1.1.0-rc.0", "annotated": True, "signed": True, "has_notes": True, "branch": "release/1.1"},
    {"name": "v1.1.0", "annotated": True, "signed": True, "has_notes": True, "branch": "main"},
]


def test_audit_tag_history_pass_signed() -> None:
    res = audit_tag_history(GOOD_TAGS, require_signed=True)
    assert res["passed"] is True
    assert res["error_count"] == 0
    assert res["warning_count"] == 0


def test_audit_tag_history_detects_bad_prefix_unsigned_and_order() -> None:
    bad = [
        {"name": "v2.0.0", "annotated": False, "signed": False, "has_notes": False},
        {"name": "1.5.0"},
        {"name": "v1.9.0"},
        {"name": "v2.0.0"},
    ]
    res = audit_tag_history(bad, require_signed=True)
    assert res["passed"] is False
    rules = {f["rule"] for f in res["findings"]}
    assert {"lightweight_tag", "unsigned_tag", "missing_release_notes", "invalid_semver", "non_monotonic_order", "duplicate_tag"} <= rules


def test_detect_version_gaps_and_stray_prerelease() -> None:
    tags = ["v1.0.0", "v1.3.0", "v3.0.0", "v3.1.0-beta.0"]
    res = detect_version_gaps(tags)
    assert res["gap_count"] == 2
    assert res["stray_prerelease_count"] == 1
    assert res["stray_prereleases"][0]["core_version"] == "3.1.0"


def test_check_release_branch_parity() -> None:
    tags = [
        {"name": "v1.0.0", "branch": "main"},
        {"name": "v1.0.1", "branch": "release/1.0"},
        {"name": "v1.0.2", "branch": "feat/experimental"},
    ]
    res = check_release_branch_parity(tags)
    assert res["passed"] is False
    assert res["violation_count"] == 1
    assert res["violations"][0]["tag"] == "v1.0.2"


def test_render_tag_qa_report_pass_and_fail() -> None:
    ok = render_tag_qa_report(GOOD_TAGS, require_signed=True)
    assert ok["passed"] is True
    assert "PASS" in ok["markdown"]

    fail = render_tag_qa_report([{"name": "v1.0.0", "branch": "wip"}])
    assert fail["passed"] is False
    assert "Branch Parity Violations" in fail["markdown"]


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        audit_tag_history([])
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_no_prefix_mode() -> None:
    res = audit_tag_history(["1.0.0", "1.0.1"], required_prefix="")
    assert res["passed"] is True


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-git-tag-policy-qa"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("audit_tag_history", {"tags": GOOD_TAGS})
    assert out["passed"] is True

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
