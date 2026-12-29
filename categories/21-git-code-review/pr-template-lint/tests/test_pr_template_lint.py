"""Unit tests for pr_template_lint."""

from __future__ import annotations

import json
import pytest

from src.pr_template_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_pr_body,
    detect_missing_evidence,
    generate_pr_template,
    handle_tool_call,
    main,
    parse_pr_checklist,
)

GOOD_BODY = """## Summary
Adds bounded retry backoff for transient API timeouts.

Closes #128

## Test Plan
Ran `python -m pytest -q` -> 14 passed in 0.04s.

## Risk & Rollback
Low risk; revert commit if retry latency increases.

## Checklist
- [x] Added unit tests
- [x] Self-reviewed diff
"""


def test_audit_pr_body_pass_scores_100() -> None:
    res = audit_pr_body(GOOD_BODY)
    assert res["status"] == "pass"
    assert res["score"] == 100
    assert res["finding_count"] == 0


def test_audit_pr_body_detects_missing_sections_and_breaking() -> None:
    poor = "Quick tweak. <!-- TODO fill -->\n- [ ] Test\n"
    res = audit_pr_body(poor, is_breaking=True)
    assert res["status"] == "fail"
    rules = {f["rule"] for f in res["findings"]}
    assert "missing_summary" in rules
    assert "missing_issue_link" in rules
    assert "missing_risk_rollback" in rules
    assert "missing_breaking_notes" in rules
    assert "unchecked_checklist" in rules
    assert "template_placeholders" in rules


def test_parse_pr_checklist_metrics() -> None:
    res = parse_pr_checklist("- [x] One\n- [ ] Two\n- [X] Three\n")
    assert res["total_items"] == 3
    assert res["checked_count"] == 2
    assert res["unchecked_count"] == 1
    assert res["completion_pct"] == 66.7
    assert res["unchecked_items"] == ["Two"]


def test_detect_missing_evidence_vague_claim() -> None:
    res = detect_missing_evidence("Tested locally, works on my machine.")
    assert res["evidence_complete"] is False
    assert res["has_outcome"] is False
    assert any("vague" in iss.lower() for iss in res["issues"])


def test_detect_missing_evidence_complete() -> None:
    res = detect_missing_evidence(GOOD_BODY)
    assert res["evidence_complete"] is True
    assert res["has_command"] is True
    assert res["has_outcome"] is True


def test_generate_pr_template_variants() -> None:
    tpl = generate_pr_template("security", include_zh=True)
    assert "Security Impact" in tpl["markdown"]
    assert "验证证据" in tpl["markdown"]

    en_only = generate_pr_template("fix", include_zh=False)
    assert "Root Cause & Fix" in en_only["markdown"]
    assert "验证证据" not in en_only["markdown"]


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        audit_pr_body("   ")
    with pytest.raises(ValueError):
        generate_pr_template("unknown-kind")
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-pr-template-lint"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("audit_pr_body", {"body": GOOD_BODY})
    assert out["status"] == "pass"

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
