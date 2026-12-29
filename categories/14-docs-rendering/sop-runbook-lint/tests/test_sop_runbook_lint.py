"""Unit tests for sop-runbook-lint plugin."""

from __future__ import annotations

import json

import pytest

from src.sop_runbook_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_runbook,
    check_runbook_anchors,
    extract_sop_checklist,
    handle_tool_call,
    main,
    render_readiness_markdown,
)

GOOD_RUNBOOK = """---
owner: platform-sre
last_reviewed: 2026-12-01
---
## Prerequisites
- Confirm change ticket approval.
- Verify read-only dashboard access.

## Procedure
1. Drain traffic from node A.
2. Deploy release candidate tag v2.4.1.
See [Rollback](#rollback) if error rate spikes.

## Verification
- [ ] Confirm HTTP 200 rate above 99.9%.
- [ ] Check p99 latency baseline.

## Rollback
1. Restore previous image tag v2.4.0.
2. Re-enable traffic routing on node A.

## Escalation
- Notify on-call lead via incident channel.
"""


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-sop-runbook-lint"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_runbook",
        "check_runbook_anchors",
        "extract_sop_checklist",
        "render_readiness_markdown",
    }


def test_audit_runbook_ready() -> None:
    res = audit_runbook(GOOD_RUNBOOK, reference_date="2026-12-26")
    assert res["ready"] is True
    assert res["score"] == 100
    assert res["review_fresh"] is True
    assert res["missing_sections"] == []


def test_audit_runbook_missing_rollback_stale_and_risky() -> None:
    bad = "---\nlast_reviewed: 2025-01-01\n---\n## Steps\n1. Run DROP TABLE tmp_old;\nSee [broken](#missing)."
    res = audit_runbook(bad, max_review_age_days=180, reference_date="2026-12-26")
    assert res["ready"] is False
    codes = {f["code"] for f in res["findings"]}
    assert "MISSING_ROLLBACK" in codes
    assert "MISSING_VERIFICATION" in codes
    assert "STALE_REVIEW" in codes
    assert "BROKEN_ANCHORS" in codes
    assert "RISKY_OPERATION" in codes


def test_check_runbook_anchors_ok_and_broken() -> None:
    ok = check_runbook_anchors(GOOD_RUNBOOK)
    assert ok["valid"] is True
    assert ok["anchors_checked"] == 1

    bad = check_runbook_anchors("## Intro\nJump to [nowhere](#does-not-exist).")
    assert bad["valid"] is False
    assert bad["broken_count"] == 1


def test_extract_sop_checklist_grouped_by_phase() -> None:
    cl = extract_sop_checklist(GOOD_RUNBOOK)
    assert cl["total_steps"] == 9
    assert cl["phase_counts"]["prerequisites"] == 2
    assert cl["phase_counts"]["rollback"] == 2
    assert cl["items"][0]["id"] == "STEP-001"


def test_render_readiness_markdown_output() -> None:
    out = render_readiness_markdown(GOOD_RUNBOOK, title="API Restart SOP", reference_date="2026-12-26")
    assert out["ready"] is True
    assert "# API Restart SOP" in out["markdown"]
    assert "`READY`" in out["markdown"]


def test_audit_invalid_max_age_raises() -> None:
    with pytest.raises(ValueError, match="must be positive"):
        audit_runbook(GOOD_RUNBOOK, max_review_age_days=0)


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("extract_sop_checklist", {"markdown": GOOD_RUNBOOK})
    assert out["total_steps"] == 9
