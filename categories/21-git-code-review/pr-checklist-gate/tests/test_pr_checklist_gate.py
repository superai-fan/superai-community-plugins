"""Unit tests for pr_checklist_gate."""

from __future__ import annotations

import json
import pytest

from src.pr_checklist_gate import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_review_checklist,
    compare_policy_profiles,
    evaluate_pr_gate,
    handle_tool_call,
    lint_pr_description,
    main,
)

GOOD_PR = {
    "title": "feat(cache): add bounded LRU eviction",
    "body": "Adds bounded memory cache to reduce lookup latency.\n\nCloses #42\n\n## Test Plan\nRan pytest suite.",
    "labels": ["enhancement"],
    "changed_files": ["src/cache.py", "tests/test_cache.py", "CHANGELOG.md"],
    "approvals": 2,
    "ci_passed": True,
    "draft": False,
    "has_conflicts": False,
    "unresolved_threads": 0,
    "lines_changed": 120,
    "test_lines": 40,
}


def test_evaluate_pr_gate_pass() -> None:
    res = evaluate_pr_gate(GOOD_PR, policy="strict")
    assert res["decision"] == "pass"
    assert res["mergeable"] is True
    assert res["counts"]["block"] == 0
    assert res["counts"]["warn"] == 0


def test_evaluate_pr_gate_blocks_on_ci_label_draft_conflicts() -> None:
    bad_pr = {
        "title": "WIP stuff",
        "body": "short",
        "labels": ["do-not-merge"],
        "approvals": 0,
        "ci_passed": False,
        "draft": True,
        "has_conflicts": True,
        "unresolved_threads": 3,
        "lines_changed": 800,
        "test_lines": 0,
    }
    res = evaluate_pr_gate(bad_pr, policy="default")
    assert res["decision"] == "block"
    assert res["mergeable"] is False
    blockers = {c["id"] for c in res["checks"] if c["status"] == "block"}
    assert {"draft_state", "merge_conflicts", "blocking_labels", "ci_status", "approvals", "review_threads"} <= blockers


def test_evaluate_pr_gate_custom_policy_and_warnings() -> None:
    pr = {**GOOD_PR, "lines_changed": 600, "test_lines": 10}
    res = evaluate_pr_gate(pr, policy={"max_lines_changed": 200, "min_test_ratio": 0.2})
    assert res["policy"] == "custom"
    assert res["decision"] == "pass_with_warnings"
    assert res["mergeable"] is True


def test_compare_policy_profiles() -> None:
    pr = {
        **GOOD_PR,
        "approvals": 1,
        "changed_files": ["src/cache.py", "tests/test_cache.py"],
    }
    comp = compare_policy_profiles(pr)
    assert comp["profiles"]["default"]["mergeable"] is True
    assert comp["profiles"]["hotfix"]["mergeable"] is True
    assert comp["profiles"]["strict"]["mergeable"] is False
    assert "approvals" in comp["profiles"]["strict"]["blockers"]
    assert "changelog_entry" in comp["profiles"]["strict"]["blockers"]


def test_lint_pr_description() -> None:
    good = lint_pr_description(GOOD_PR["title"], GOOD_PR["body"])
    assert good["score"] == 100
    assert good["referenced_issues"] == ["#42"]

    poor = lint_pr_description("update code", "ok")
    assert poor["score"] == 0
    assert len(poor["findings"]) == 4


def test_build_review_checklist_adds_domain_items() -> None:
    pr = {
        **GOOD_PR,
        "title": "feat(auth)!: rotate token signing key",
        "changed_files": ["src/auth/keys.py", "db/migrations/002.sql", "config/app.yaml"],
    }
    res = build_review_checklist(pr, policy="default")
    assert res["domain_item_count"] == 4
    md = res["markdown"]
    assert "Security reviewer" in md
    assert "Database migration" in md
    assert "Breaking change migration note" in md


def test_invalid_policy_and_dispatch_errors() -> None:
    with pytest.raises(ValueError, match="Unknown policy"):
        evaluate_pr_gate(GOOD_PR, policy="enterprise-turbo")
    with pytest.raises(ValueError):
        evaluate_pr_gate("not-a-dict")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-pr-checklist-gate"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("evaluate_pr_gate", {"pr": GOOD_PR, "policy": "default"})
    assert out["decision"] == "pass"

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
