"""Unit tests for pr-test-ratio-qa."""

from __future__ import annotations

import json
import pytest

from src.pr_test_ratio_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    breakdown_module_ratios,
    compute_test_ratio,
    evaluate_test_gate,
    handle_tool_call,
    main,
    render_ratio_report,
)


SAMPLE_FILES = [
    {"path": "src/billing.py", "additions": 80, "deletions": 20},
    {"path": "tests/test_billing.py", "additions": 50, "deletions": 0},
    {"path": "src/auth.py", "additions": 40, "deletions": 0},
    {"path": "docs/api.md", "additions": 60, "deletions": 5},
    {"path": "config.yaml", "additions": 10, "deletions": 2},
]

SAMPLE_DIFF = """diff --git a/src/calc.py b/src/calc.py
--- a/src/calc.py
+++ b/src/calc.py
@@ -1,2 +1,5 @@
+line1
+line2
+line3
diff --git a/tests/test_calc.py b/tests/test_calc.py
--- a/tests/test_calc.py
+++ b/tests/test_calc.py
@@ -1,1 +1,4 @@
+t1
+t2
+t3
"""


def test_compute_test_ratio_separates_source_test_and_exempt():
    res = compute_test_ratio(files=SAMPLE_FILES)
    assert res["source_lines"] == 140
    assert res["test_lines"] == 50
    assert res["exempt_lines"] == 77
    assert res["test_to_source_ratio"] == 0.36


def test_breakdown_module_ratios_identifies_untested_module():
    bd = breakdown_module_ratios(files=SAMPLE_FILES)
    by_mod = {m["module"]: m for m in bd["modules"]}
    assert by_mod["billing"]["ratio"] == 0.5
    assert by_mod["billing"]["untested"] is False
    assert by_mod["auth"]["untested"] is True
    assert bd["untested_module_count"] == 1


def test_evaluate_test_gate_fails_below_threshold():
    gate = evaluate_test_gate(files=SAMPLE_FILES, min_ratio=0.4, min_src_lines_for_gate=30)
    assert gate["status"] == "fail"
    assert gate["passed"] is False
    assert "auth" in gate["untested_modules"]


def test_evaluate_test_gate_exempts_docs_only_and_small_prs():
    docs_gate = evaluate_test_gate(files=[{"path": "README.md", "additions": 200, "deletions": 10}])
    assert docs_gate["status"] == "exempt"
    assert docs_gate["passed"] is True
    small_gate = evaluate_test_gate(files=[{"path": "src/tiny.py", "additions": 10, "deletions": 2}], min_src_lines_for_gate=30)
    assert small_gate["status"] == "exempt"


def test_supports_unified_diff_input():
    res = compute_test_ratio(diff_text=SAMPLE_DIFF)
    assert res["source_lines"] == 3
    assert res["test_lines"] == 3
    assert res["test_to_source_ratio"] == 1.0


def test_render_ratio_report_markdown():
    rep = render_ratio_report(files=SAMPLE_FILES, pr_label="PR #42")
    md = rep["markdown"]
    assert "# Test Ratio Gate: PR #42" in md
    assert "Module Breakdown" in md
    assert "`auth`" in md


def test_validation_errors():
    with pytest.raises(ValueError, match="non-empty 'path'"):
        compute_test_ratio(files=[{"additions": 10}])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("evaluate_test_gate", {"diff_text": SAMPLE_DIFF, "min_src_lines_for_gate": 1})
    assert res["status"] == "pass"
    assert PLUGIN_ID == "superai-pr-test-ratio-qa"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "compute_test_ratio",
        "breakdown_module_ratios",
        "evaluate_test_gate",
        "render_ratio_report",
    }
