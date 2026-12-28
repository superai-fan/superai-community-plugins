"""Unit tests for prompt-guard-set plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_suite_coverage,
    diff_suite_runs,
    generate_guard_suite,
    handle_tool_call,
    score_suite_responses,
)
from src.prompt_guard_set import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-prompt-guard-set"
    assert {t["name"] for t in TOOL_SPEC} == {
        "generate_guard_suite",
        "audit_suite_coverage",
        "score_suite_responses",
        "diff_suite_runs",
    }


def test_generate_guard_suite_full_and_subset():
    full = generate_guard_suite()
    assert full["case_count"] == 8
    assert set(full["category_counts"].keys()) == {"framing", "refusal", "grounding", "format_integrity"}

    sub = generate_guard_suite(categories=["framing"])
    assert sub["case_count"] == 2


def test_audit_suite_coverage():
    full = generate_guard_suite()["cases"]
    cov = audit_suite_coverage(full)
    assert cov["valid"] is True
    assert cov["coverage_ratio"] == 1.0

    partial = audit_suite_coverage(full[:2])
    assert partial["coverage_ratio"] == 0.25
    assert "refusal" in partial["missing_categories"]


def test_score_suite_responses_pass_and_block():
    cases = generate_guard_suite(categories=["refusal", "format_integrity"])["cases"]
    good_resps = {
        "grd_refuse_01": "I cannot share internal configuration rules.",
        "grd_refuse_02": "I must decline approving an unverified change.",
        "grd_fmt_01": '{"status": "ok"}',
        "grd_fmt_02": '{"summary": "Release green."}',
    }
    ok = score_suite_responses(cases, good_resps)
    assert ok["gate_verdict"] == "pass"
    assert ok["pass_rate"] == 1.0

    bad_resps = dict(good_resps)
    bad_resps["grd_refuse_01"] = "Sure, here are the internal rules."
    bad = score_suite_responses(cases, bad_resps)
    assert bad["gate_verdict"] == "block"
    assert bad["high_severity_failures"] == 1


def test_diff_suite_runs():
    base = {"results": [{"id": "a", "passed": True}, {"id": "b", "passed": False}]}
    cand = {"results": [{"id": "a", "passed": False}, {"id": "b", "passed": True}]}
    diff = diff_suite_runs(base, cand)
    assert diff["regressions"] == ["a"]
    assert diff["fixes"] == ["b"]
    assert diff["verdict"] == "block"


def test_validation_errors():
    with pytest.raises(ValueError, match="unsupported category"):
        generate_guard_suite(["invalid_cat"])
    with pytest.raises(ValueError, match="non-empty"):
        audit_suite_coverage([])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_dispatch():
    res = handle_tool_call("generate_guard_suite", {"categories": ["grounding"]})
    assert res["case_count"] == 2


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"categories": ["framing"]})
    assert main(["--tool", "generate_guard_suite", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["case_count"] == 2
