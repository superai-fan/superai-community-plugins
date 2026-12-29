"""Unit tests for repo-health-score."""

from __future__ import annotations

import json
import pytest

from src.repo_health_score import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_repo_snapshots,
    evaluate_repo_health,
    handle_tool_call,
    main,
    plan_remediation,
    render_health_scorecard,
)


HEALTHY_FILES = [
    "LICENSE",
    "NOTICE",
    "README.md",
    "CHANGELOG.md",
    "docs/architecture.md",
    "SECURITY.md",
    "uv.lock",
    ".gitignore",
    "CONTRIBUTING.md",
    "CODE_OF_CONDUCT.md",
    "CODEOWNERS",
    "tests/test_core.py",
    ".ci/workflows/test.yml",
    "pyproject.toml",
]

MINIMAL_FILES = [
    "README.md",
    "src/app.py",
]


def test_evaluate_healthy_repo_gets_grade_a():
    res = evaluate_repo_health(
        HEALTHY_FILES,
        metadata={"has_semver_tags": True, "branch_protection_enabled": True},
        repo_name="acme-lib",
    )
    assert res["repo_name"] == "acme-lib"
    assert res["overall_score"] == 100.0
    assert res["grade"] == "A"
    assert res["missing_count"] == 0


def test_evaluate_minimal_repo_gets_grade_f():
    res = evaluate_repo_health(MINIMAL_FILES, repo_name="tiny")
    assert res["grade"] == "F"
    assert res["passed_count"] == 1
    assert res["missing_count"] > 10


def test_evaluate_normalizes_paths_and_custom_weights():
    res = evaluate_repo_health(
        ["./README.md", "docs\\guide.md", "LICENSE"],
        category_weights={"legal": 50, "docs": 50, "security": 0, "governance": 0, "ci_testing": 0, "release": 0},
    )
    assert res["categories"]["legal"]["score"] == 66.7
    assert res["overall_score"] > 60.0


def test_plan_remediation_prioritizes_high_roi_gaps():
    plan = plan_remediation(MINIMAL_FILES, target_score=70.0)
    assert plan["target_met"] is False
    assert plan["projected_score"] >= 70.0
    assert len(plan["recommended_for_target"]) >= 1
    rois = [item["roi_index"] for item in plan["actions"]]
    assert rois == sorted(rois, reverse=True)


def test_compare_repo_snapshots_detects_fix_and_regression():
    base = evaluate_repo_health(["README.md", "LICENSE"])
    curr = evaluate_repo_health(["README.md", "SECURITY.md", "tests/test_a.py"])
    diff = compare_repo_snapshots(base, curr)
    assert "security_policy" in diff["fixed_checks"]
    assert "automated_tests" in diff["fixed_checks"]
    assert "license_file" in diff["regressed_checks"]
    assert diff["trend"] == "improved"


def test_render_health_scorecard_markdown():
    card = render_health_scorecard(["README.md", "LICENSE"], repo_name="demo-repo")
    md = card["markdown"]
    assert "# Repository Health Scorecard: demo-repo" in md
    assert "Category Breakdown" in md
    assert "Priority Remediations" in md


def test_validation_errors():
    with pytest.raises(ValueError, match="Unknown category"):
        evaluate_repo_health(MINIMAL_FILES, category_weights={"invalid_cat": 10})
    with pytest.raises(ValueError, match="greater than zero"):
        evaluate_repo_health(
            MINIMAL_FILES,
            category_weights={"legal": 0, "docs": 0, "security": 0, "governance": 0, "ci_testing": 0, "release": 0},
        )
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("evaluate_repo_health", {"files": ["README.md", "LICENSE"]})
    assert res["passed_count"] == 2
    assert PLUGIN_ID == "superai-repo-health-score"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "evaluate_repo_health",
        "plan_remediation",
        "compare_repo_snapshots",
        "render_health_scorecard",
    }
