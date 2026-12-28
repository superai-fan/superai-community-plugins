"""Unit tests for pr-doc-sync-gate."""

from __future__ import annotations

import json
import pytest

from src.pr_doc_sync_gate import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_doc_freshness,
    check_doc_sync,
    handle_tool_call,
    main,
    render_doc_sync_report,
    resolve_required_docs,
)


def test_resolve_required_docs_matches_api_and_auth():
    res = resolve_required_docs(["src/api/orders.py", "src/auth/jwt.py", "src/utils/fmt.py"])
    assert res["triggered_rule_count"] == 2
    assert res["unsatisfied_count"] == 2
    ids = {r["rule_id"] for r in res["triggered_rules"]}
    assert ids == {"public_api", "security_module"}


def test_check_doc_sync_fails_without_doc_update_and_passes_with_doc():
    fail = check_doc_sync(["src/api/orders.py"])
    assert fail["status"] == "fail"
    assert fail["passed"] is False
    ok = check_doc_sync(["src/api/orders.py", "docs/api-orders.md"])
    assert ok["status"] == "pass"
    assert ok["passed"] is True


def test_check_doc_sync_honors_exempt_label():
    res = check_doc_sync(["src/api/orders.py"], labels=["no-docs-needed"])
    assert res["status"] == "exempt"
    assert res["passed"] is True
    assert res["exempt_labels_matched"] == ["no-docs-needed"]


def test_check_doc_sync_enforces_changelog_on_feat():
    miss = check_doc_sync(
        ["src/core/engine.py"],
        require_changelog_on_feat=True,
        pr_title="feat: streaming mode",
    )
    assert miss["passed"] is False
    assert miss["missing_changelog"] is True
    ok = check_doc_sync(
        ["src/core/engine.py", "CHANGELOG.md"],
        require_changelog_on_feat=True,
        pr_title="feat: streaming mode",
    )
    assert ok["passed"] is True


def test_audit_doc_freshness_flags_stale_pair():
    res = audit_doc_freshness(
        [
            {"code_path": "src/api/v1.py", "doc_path": "docs/api.md", "code_days_ago": 5, "doc_days_ago": 60},
            {"code_path": "src/cli/main.py", "doc_path": "docs/cli.md", "code_days_ago": 10, "doc_days_ago": 12},
        ],
        max_lag_days=30,
    )
    assert res["passed"] is False
    assert res["stale_count"] == 1
    assert res["pairs"][0]["doc_lag_days"] == 55.0


def test_render_doc_sync_report_markdown():
    rep = render_doc_sync_report(["src/api/orders.py"], pr_title="Add Orders API")
    md = rep["markdown"]
    assert "# Doc Sync Gate: Add Orders API" in md
    assert "FAIL" in md
    assert "Public API / Schema change" in md


def test_validation_errors():
    with pytest.raises(ValueError, match="requires 'id'"):
        resolve_required_docs(["a.py"], rules=[{"code_patterns": ["*.py"]}])
    with pytest.raises(ValueError, match="requires 'code_path'"):
        audit_doc_freshness([{"code_path": "a.py"}])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("check_doc_sync", {"changed_files": ["src/cli/app.py", "README.md"]})
    assert res["passed"] is True
    assert PLUGIN_ID == "superai-pr-doc-sync-gate"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "resolve_required_docs",
        "check_doc_sync",
        "audit_doc_freshness",
        "render_doc_sync_report",
    }
