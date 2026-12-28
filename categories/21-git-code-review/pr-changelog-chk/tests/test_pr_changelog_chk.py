"""Unit tests for pr-changelog-chk."""

from __future__ import annotations

import json
import pytest

from src.pr_changelog_chk import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_pr_batch,
    check_pr_changelog,
    handle_tool_call,
    main,
    render_changelog_gate_md,
    suggest_changelog_entry,
)


SAMPLE_PRS = [
    {
        "number": 10,
        "title": "feat(api): add batch query",
        "labels": ["feature"],
        "changed_files": ["src/api.py", "CHANGELOG.md"],
        "changelog_diff": "+ - **api**: add batch query (#10)",
    },
    {
        "number": 11,
        "title": "fix(core): handle null key",
        "labels": ["feature"],
        "changed_files": ["src/core.py"],
    },
    {
        "number": 12,
        "title": "chore: update lint config",
        "labels": ["chore"],
        "changed_files": ["pyproject.toml"],
    },
    {
        "number": 13,
        "title": "random title without prefix",
        "labels": [],
        "changed_files": ["src/x.py"],
    },
]


def test_clean_feat_pr_with_changelog_passes():
    res = check_pr_changelog(**SAMPLE_PRS[0])
    assert res["status"] == "pass"
    assert res["passed"] is True
    assert res["finding_count"] == 0


def test_fix_pr_catches_label_mismatch_and_missing_changelog():
    res = check_pr_changelog(**SAMPLE_PRS[1])
    assert res["passed"] is False
    rules = {f["rule"] for f in res["findings"]}
    assert "title_label_mismatch" in rules
    assert "missing_changelog_entry" in rules


def test_exempt_label_allows_missing_changelog():
    res = check_pr_changelog(
        title="fix: internal typo",
        number=20,
        labels=["skip-changelog"],
        changed_files=["src/internal.py"],
    )
    assert res["status"] == "exempt"
    assert res["passed"] is True


def test_suggest_changelog_entry_formats_breaking_and_scope():
    sug = suggest_changelog_entry("feat(auth)!: drop legacy cookie", number=99)
    assert sug["breaking"] is True
    assert "**BREAKING**" in sug["entry"]
    assert "**auth**" in sug["entry"]
    assert "(#99)" in sug["entry"]


def test_audit_pr_batch_computes_compliance():
    batch = audit_pr_batch(SAMPLE_PRS)
    assert batch["total_prs"] == 4
    assert batch["passed_count"] == 2
    assert batch["failed_count"] == 2
    assert batch["compliance_pct"] == 50.0


def test_render_changelog_gate_md():
    rep = render_changelog_gate_md(SAMPLE_PRS, repo_name="acme-core")
    md = rep["markdown"]
    assert "# PR Changelog Gate Report: acme-core" in md
    assert "missing_changelog_entry" in md
    assert "non_conventional_title" in md


def test_validation_errors():
    with pytest.raises(ValueError, match="non-empty"):
        check_pr_changelog("")
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("suggest_changelog_entry", {"title": "perf: speed up sort", "number": 7})
    assert res["section"] == "Changed"
    assert PLUGIN_ID == "superai-pr-changelog-chk"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "check_pr_changelog",
        "audit_pr_batch",
        "suggest_changelog_entry",
        "render_changelog_gate_md",
    }
