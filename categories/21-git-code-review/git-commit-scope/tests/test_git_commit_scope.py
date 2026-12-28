"""Unit tests for git-commit-scope."""

from __future__ import annotations

import json
import pytest

from src.git_commit_scope import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    main,
    render_scope_audit_report,
    suggest_scope_from_files,
    summarize_scope_taxonomy,
    validate_commit_scopes,
)


ACTIVE_SCOPES = ["auth", "billing", "gateway", "web-ui"]
RETIRED_SCOPES = ["legacy-api"]

SAMPLE_COMMITS = [
    "feat(gateway): add rate limiter",
    "fix(bililng): correct rounding",
    "refactor(legacy-api): remove dead route",
    "feat: unscoped new feature",
    "chore(docs): update guide",
    "fix(AUTH): uppercase scope",
    "random commit message",
]


def test_validate_commit_scopes_catches_typo_retired_missing_and_case():
    res = validate_commit_scopes(SAMPLE_COMMITS, ACTIVE_SCOPES, retired_scopes=RETIRED_SCOPES)
    by_hdr = {r["header"]: r for r in res["results"]}
    assert by_hdr["feat(gateway): add rate limiter"]["status"] == "valid"
    assert by_hdr["chore(docs): update guide"]["status"] == "valid"
    assert by_hdr["fix(bililng): correct rounding"]["rule"] == "unknown_scope"
    assert by_hdr["fix(bililng): correct rounding"]["suggestion"] == "billing"
    assert by_hdr["refactor(legacy-api): remove dead route"]["rule"] == "retired_scope"
    assert by_hdr["feat: unscoped new feature"]["rule"] == "missing_scope"
    assert by_hdr["fix(AUTH): uppercase scope"]["rule"] == "non_lowercase_scope"
    assert by_hdr["random commit message"]["rule"] == "non_conventional"


def test_suggest_scope_from_files_single_and_multi():
    one = suggest_scope_from_files(["packages/billing/calc.py", "packages/billing/tests/test_calc.py"])
    assert one["recommended_scope"] == "billing"
    assert one["multi_scope"] is False
    two = suggest_scope_from_files(["apps/web-ui/index.ts", "packages/gateway/router.py"])
    assert two["multi_scope"] is True
    assert "web-ui" in two["recommended_scope"]


def test_summarize_scope_taxonomy_counts_correctly():
    tax = summarize_scope_taxonomy(SAMPLE_COMMITS)
    assert tax["total_commits"] == 7
    assert tax["non_conventional_count"] == 1
    assert tax["unscoped_count"] == 1


def test_multi_scope_comma_separated_validates():
    res = validate_commit_scopes(["feat(auth,gateway): share token claims"], ACTIVE_SCOPES)
    assert res["valid_count"] == 1


def test_render_scope_audit_report_markdown():
    rep = render_scope_audit_report(SAMPLE_COMMITS, ACTIVE_SCOPES, retired_scopes=RETIRED_SCOPES, repo_name="mono")
    md = rep["markdown"]
    assert "# Commit Scope Audit: mono" in md
    assert "unknown_scope" in md
    assert "billing" in md


def test_empty_commits_returns_100_compliance():
    res = validate_commit_scopes([], ACTIVE_SCOPES)
    assert res["compliance_pct"] == 100.0
    assert res["total_commits"] == 0


def test_validation_errors():
    with pytest.raises(ValueError, match="must be lists"):
        validate_commit_scopes("not-a-list", ACTIVE_SCOPES)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("suggest_scope_from_files", {"files": ["packages/auth/login.py"]})
    assert res["recommended_scope"] == "auth"
    assert PLUGIN_ID == "superai-git-commit-scope"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "validate_commit_scopes",
        "suggest_scope_from_files",
        "summarize_scope_taxonomy",
        "render_scope_audit_report",
    }
