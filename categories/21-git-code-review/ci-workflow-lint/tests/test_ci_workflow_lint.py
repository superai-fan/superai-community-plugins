"""Unit tests for ci_workflow_lint."""

from __future__ import annotations

import json
import pytest

from src.ci_workflow_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_action_pinning,
    audit_cache_and_concurrency,
    audit_workflow_security,
    evaluate_ci_workflow,
    handle_tool_call,
    main,
)

GOOD_WF = """name: CI
permissions:
  contents: read
concurrency:
  group: ci-main
  cancel-in-progress: true
jobs:
  test:
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - uses: actions/checkout@0123456789abcdef0123456789abcdef01234567
      - uses: ./local-action
      - uses: actions/setup-python@abcdef0123456789abcdef0123456789abcdef01
        with:
          cache: pip
"""

BAD_WF = """name: Risky
on: pull_request_target
permissions: write-all
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/cache@v3
        with:
          key: static-key
      - run: echo "${{ github.event.pull_request.title }}"
"""


def test_audit_action_pinning_good_and_bad() -> None:
    good = audit_action_pinning(GOOD_WF)
    assert good["all_pinned"] is True
    assert good["pinning_pct"] == 100.0

    bad = audit_action_pinning(BAD_WF)
    assert bad["all_pinned"] is False
    assert bad["unpinned_count"] == 2


def test_audit_workflow_security_flags_risks() -> None:
    res = audit_workflow_security(BAD_WF)
    assert res["passed"] is False
    rules = {f["rule"] for f in res["findings"]}
    assert "write_all_permissions" in rules
    assert "pull_request_target_trigger" in rules
    assert "untrusted_expression_interpolation" in rules
    assert "missing_timeout" in rules


def test_audit_cache_and_concurrency() -> None:
    good = audit_cache_and_concurrency(GOOD_WF)
    assert good["has_cancel_in_progress"] is True
    assert good["has_dependency_cache"] is True
    assert good["finding_count"] == 0

    bad = audit_cache_and_concurrency(BAD_WF)
    rules = {f["rule"] for f in bad["findings"]}
    assert "missing_concurrency" in rules
    assert "static_cache_key" in rules


def test_evaluate_ci_workflow_scores_and_markdown() -> None:
    ok = evaluate_ci_workflow(GOOD_WF, filename="good.yml")
    assert ok["passed"] is True
    assert ok["score"] == 100
    assert "PASS" in ok["markdown"]

    bad = evaluate_ci_workflow(BAD_WF, filename="bad.yml")
    assert bad["passed"] is False
    assert "FAIL" in bad["markdown"]
    assert "Unpinned Actions" in bad["markdown"]


def test_missing_permissions_warning() -> None:
    wf = "jobs:\n  test_job:\n    timeout-minutes: 5\n"
    res = audit_workflow_security(wf)
    assert any(f["rule"] == "missing_permissions" for f in res["findings"])


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        audit_action_pinning("   ")
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_local_action_treated_as_pinned() -> None:
    res = audit_action_pinning("steps:\n  - uses: ./scripts/check\n")
    assert res["all_pinned"] is True


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-ci-workflow-lint"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("evaluate_ci_workflow", {"workflow_yaml": GOOD_WF})
    assert out["passed"] is True

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
