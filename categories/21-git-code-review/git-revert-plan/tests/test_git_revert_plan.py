"""Unit tests for git_revert_plan."""

from __future__ import annotations

import json
import pytest

from src.git_revert_plan import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_revert_hazards,
    build_rollback_checklist,
    detect_downstream_conflicts,
    handle_tool_call,
    main,
    plan_revert_sequence,
)

HISTORY = [
    {"sha": "c1", "subject": "feat: add cache", "parents": [], "files": ["src/cache.py"]},
    {"sha": "c2", "subject": "feat: add migration", "parents": ["c1"], "files": ["db/migrations/001.sql"]},
    {"sha": "c3", "subject": "merge feature", "parents": ["c2", "f1"], "files": ["src/api.py"]},
    {"sha": "c4", "subject": "fix: tweak cache ttl", "parents": ["c3"], "files": ["src/cache.py"]},
    {"sha": "c5", "subject": "docs: update readme", "parents": ["c4"], "files": ["README.md"]},
]


def test_plan_revert_sequence_newest_first_with_merge_flag() -> None:
    res = plan_revert_sequence(HISTORY, ["c1", "c3", "unknown"])
    assert res["revert_order"] == ["c3", "c1"]
    assert res["missing_shas"] == ["unknown"]
    assert "-m 1" in res["steps"][0]["command"]
    assert "-m 1" not in res["steps"][1]["command"]


def test_detect_downstream_conflicts() -> None:
    res = detect_downstream_conflicts(HISTORY, ["c1"])
    assert res["has_downstream_conflicts"] is True
    assert res["conflict_count"] == 1
    assert res["downstream_commits"][0]["downstream_sha"] == "c4"
    assert res["downstream_commits"][0]["overlapping_files"] == ["src/cache.py"]


def test_audit_revert_hazards_migration_and_merge() -> None:
    res = audit_revert_hazards(HISTORY, ["c2", "c3"])
    assert res["risk_level"] == "high"
    rules = {h["rule"] for h in res["hazards"]}
    assert "irreversible_migration" in rules
    assert "merge_commit_revert" in rules


def test_build_rollback_checklist_ready_and_blocked() -> None:
    ready = build_rollback_checklist(HISTORY, ["c5"], service_name="web")
    assert ready["status"] == "ready"
    assert "READY" in ready["markdown"]

    blocked = build_rollback_checklist(HISTORY, ["c2"], service_name="db")
    assert blocked["status"] == "blocked"
    assert "BLOCKED" in blocked["markdown"]


def test_detect_no_downstream_when_tail_commit() -> None:
    res = detect_downstream_conflicts(HISTORY, ["c5"])
    assert res["has_downstream_conflicts"] is False


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        plan_revert_sequence([], ["c1"])
    with pytest.raises(ValueError):
        plan_revert_sequence(HISTORY, [])
    with pytest.raises(ValueError):
        detect_downstream_conflicts(HISTORY, ["nope"])
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_duplicate_sha_rejected() -> None:
    with pytest.raises(ValueError, match="Duplicate"):
        plan_revert_sequence([{"sha": "a"}, {"sha": "a"}], ["a"])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-git-revert-plan"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("plan_revert_sequence", {"commits": HISTORY, "target_shas": ["c5"]})
    assert out["target_count"] == 1

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
