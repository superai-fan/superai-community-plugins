"""Unit tests for pr_label_router."""

from __future__ import annotations

import json
import pytest

from src.pr_label_router import (
    PLUGIN_ID,
    TOOL_SPEC,
    assign_size_label,
    audit_label_rules,
    build_triage_plan,
    evaluate_pr_labels,
    handle_tool_call,
    main,
)

RULES = [
    {"label": "area/docs", "globs": ["docs/**", "*.md"], "exclude_globs": ["docs/internal/**"], "reviewers": ["@docs"]},
    {"label": "area/security", "globs": ["**/auth*.py"], "reviewers": ["@sec"], "priority": "high"},
    {"label": "docs-only", "globs": ["*.md"], "require_all": True},
]


def test_evaluate_pr_labels_matches_and_excludes() -> None:
    res = evaluate_pr_labels(
        ["docs/guide.md", "docs/internal/notes.md", "src/auth_token.py"],
        RULES,
        lines_changed=140,
    )
    assert "area/docs" in res["labels"]
    assert "area/security" in res["labels"]
    assert "size/m" in res["labels"]
    assert "docs-only" not in res["labels"]
    assert set(res["reviewers"]) == {"@docs", "@sec"}
    assert res["high_priority"] is True


def test_evaluate_pr_labels_require_all() -> None:
    res = evaluate_pr_labels(["README.md", "GUIDE.md"], RULES)
    assert "docs-only" in res["labels"]


def test_assign_size_label_buckets() -> None:
    assert assign_size_label(10)["label"] == "size/xs"
    assert assign_size_label(50)["label"] == "size/s"
    assert assign_size_label(200)["label"] == "size/m"
    assert assign_size_label(400)["label"] == "size/l"
    assert assign_size_label(800)["label"] == "size/xl"
    assert assign_size_label(1500)["label"] == "size/xxl"
    assert assign_size_label(1500)["oversized"] is True


def test_audit_label_rules_flags_issues() -> None:
    bad_rules = [
        {"label": "", "globs": ["*.py"]},
        {"label": "empty", "globs": []},
        {"label": "dup", "globs": ["src/**"]},
        {"label": "dup", "globs": ["app/**"]},
        {"label": "twin", "globs": ["app/**"]},
    ]
    res = audit_label_rules(bad_rules)
    assert res["valid"] is False
    kinds = {f["kind"] for f in res["findings"]}
    assert {"missing_label", "empty_globs", "duplicate_label", "overlapping_globs"} <= kinds


def test_build_triage_plan_risk_levels() -> None:
    high = build_triage_plan(["src/auth_token.py"], RULES, lines_changed=50)
    assert high["risk_level"] == "high"
    assert high["rules_valid"] is True

    low = build_triage_plan(["docs/faq.md"], RULES, lines_changed=15)
    assert low["risk_level"] == "low"
    assert low["size_label"] == "size/xs"


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        assign_size_label(-5)
    with pytest.raises(ValueError):
        evaluate_pr_labels("not-a-list", RULES)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        audit_label_rules("bad")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_empty_changed_files() -> None:
    res = evaluate_pr_labels([], RULES, lines_changed=0)
    assert res["labels"] == ["size/xs"]
    assert res["reviewers"] == []


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-pr-label-router"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("assign_size_label", {"lines_changed": 75})
    assert out["label"] == "size/s"

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
