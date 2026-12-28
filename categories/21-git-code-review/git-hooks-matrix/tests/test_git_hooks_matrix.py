"""Unit tests for git-hooks-matrix."""

from __future__ import annotations

import json
import pytest

from src.git_hooks_matrix import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_slow_hooks,
    compare_hook_ci_parity,
    handle_tool_call,
    main,
    render_parity_matrix,
    score_parity_maturity,
)


LOCAL_HOOKS = [
    {"id": "ruff", "stage": "pre-commit", "duration_s": 1.2, "version": "0.6.0", "args": ["--fix"]},
    {"id": "mypy", "stage": "pre-commit", "duration_s": 4.0, "version": "1.10.0"},
    {"id": "pytest", "stage": "pre-commit", "duration_s": 35.0},
    {"id": "custom-check", "stage": "pre-commit", "duration_s": 0.5},
]

CI_JOBS = [
    {"id": "ruff-lint", "duration_s": 3.0, "version": "0.6.0", "args": ["--fix"]},
    {"id": "mypy-check", "duration_s": 12.0, "version": "1.11.0"},
    {"id": "unit-tests", "duration_s": 90.0},
    {"id": "gitleaks", "duration_s": 2.0},
    {"id": "e2e", "duration_s": 240.0},
]


def test_compare_hook_ci_parity_classifies_all_states():
    res = compare_hook_ci_parity(LOCAL_HOOKS, CI_JOBS)
    by_check = {r["check"]: r["status"] for r in res["matrix"]}
    assert by_check["ruff"] == "aligned"
    assert by_check["mypy"] == "drifted"
    assert by_check["pytest"] == "duplicate_slow"
    assert by_check["custom-check"] == "local_only"
    assert by_check["secret-scan"] == "missing_local_fast"
    assert by_check["e2e"] == "ci_only"


def test_audit_slow_hooks_flags_pre_commit_and_pre_push():
    hooks = [
        {"id": "pytest-full", "stage": "pre-commit", "duration_s": 40.0},
        {"id": "e2e-suite", "stage": "pre-push", "duration_s": 150.0},
        {"id": "ruff", "stage": "pre-commit", "duration_s": 1.0},
    ]
    res = audit_slow_hooks(hooks, max_pre_commit_s=10.0, max_pre_push_s=60.0)
    assert res["passed"] is False
    assert res["offender_count"] == 2
    assert "pre-push" in res["offenders"][1]["recommendation"]
    assert "ci_only" in res["offenders"][0]["recommendation"]


def test_score_parity_maturity_perfect_when_aligned():
    aligned_local = [{"id": "ruff", "stage": "pre-commit", "duration_s": 1.0}]
    aligned_ci = [{"id": "ruff-lint", "duration_s": 4.0}]
    score = score_parity_maturity(aligned_local, aligned_ci)
    assert score["parity_score"] == 100.0
    assert score["grade"] == "A"
    assert score["ci_enforcement_pct"] == 100.0


def test_score_parity_maturity_penalizes_drift_and_gaps():
    score = score_parity_maturity(LOCAL_HOOKS, CI_JOBS)
    assert score["parity_score"] < 80.0
    assert score["ci_enforcement_pct"] < 100.0


def test_render_parity_matrix_markdown():
    rep = render_parity_matrix(LOCAL_HOOKS, CI_JOBS, repo_name="acme-api")
    md = rep["markdown"]
    assert "# Local vs CI Parity Matrix: acme-api" in md
    assert "duplicate_slow" in md
    assert "missing_local_fast" in md


def test_empty_inputs_return_perfect_score():
    score = score_parity_maturity([], [])
    assert score["parity_score"] == 100.0
    assert score["counts"]["aligned"] == 0


def test_validation_errors():
    with pytest.raises(ValueError, match="requires a non-empty 'id'"):
        compare_hook_ci_parity([{}], [])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("invalid_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("audit_slow_hooks", {"local_hooks": LOCAL_HOOKS})
    assert res["offender_count"] == 1
    assert PLUGIN_ID == "superai-git-hooks-matrix"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "compare_hook_ci_parity",
        "audit_slow_hooks",
        "score_parity_maturity",
        "render_parity_matrix",
    }
