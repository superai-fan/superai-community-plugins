"""Unit tests for commit_lint_rules."""

from __future__ import annotations

import json
import pytest

from src.commit_lint_rules import (
    PLUGIN_ID,
    TOOL_SPEC,
    autofix_commit_message,
    batch_lint_commits,
    explain_policy_rules,
    handle_tool_call,
    lint_commit_message,
    main,
)


def test_lint_valid_commit_scores_100() -> None:
    res = lint_commit_message("feat(api): add cursor pagination\n\nCloses #42")
    assert res["valid"] is True
    assert res["score"] == 100
    assert res["violations"] == []


def test_lint_custom_policy_scope_and_ticket() -> None:
    policy = {"allowed_scopes": ["api", "ui"], "require_scope": True, "require_ticket": True}
    bad = lint_commit_message("feat(core): add worker", policy=policy)
    rules = {v["rule"] for v in bad["violations"]}
    assert bad["valid"] is False
    assert "scope-enum" in rules
    assert "ticket-ref" in rules

    good = lint_commit_message("feat(api): add worker\n\nRefs PROJ-101", policy=policy)
    assert good["valid"] is True


def test_autofix_repairs_case_period_imperative_and_blank_line() -> None:
    raw = (
        "Feat(api): Added retry backoff.\n"
        "This body line is intentionally written to be longer than seventy two characters so wrapping triggers cleanly."
    )
    res = autofix_commit_message(raw)
    assert res["changed"] is True
    assert res["after_score"] > res["before_score"]
    lines = res["fixed_message"].splitlines()
    assert lines[0] == "feat(api): add retry backoff"
    assert lines[1] == ""
    assert all(len(ln) <= 72 for ln in lines[2:])


def test_lint_empty_message_and_non_conventional() -> None:
    empty = lint_commit_message("   ")
    assert empty["valid"] is False
    assert empty["score"] == 0

    raw = lint_commit_message("quick patch")
    assert raw["valid"] is False
    assert raw["violations"][0]["rule"] == "header-format"


def test_batch_lint_commits_aggregates_stats() -> None:
    res = batch_lint_commits(
        [
            "feat: add search",
            "fix: resolve timeout.",
            "bad commit",
        ]
    )
    assert res["total"] == 3
    assert res["valid_count"] == 2
    assert res["invalid_count"] == 1
    assert res["top_violations"]


def test_explain_policy_rules() -> None:
    res = explain_policy_rules({"require_ticket": True, "max_header_length": 60})
    assert res["policy"]["require_ticket"] is True
    assert res["policy"]["max_header_length"] == 60
    assert any(r["rule"] == "ticket-ref" and r["enabled"] for r in res["rules"])


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        lint_commit_message(123)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        batch_lint_commits("not-a-list")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-commit-lint-rules"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("autofix_commit_message", {"message": "Fix(ui): Updated icon."})
    assert out["fixed_message"] == "fix(ui): update icon"

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
