"""Unit tests for py-complexity-diff."""

from __future__ import annotations

import json
import pytest

from src.py_complexity_diff import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_complexity_gate,
    diff_complexity,
    handle_tool_call,
    main,
    measure_module_functions,
    render_complexity_report,
)


BASE_SRC = '''
def process(items):
    total = 0
    for item in items:
        total += item
    return total

def helper(flag):
    if flag:
        return 1
    return 0
'''

CAND_SRC = '''
def process(items):
    total = 0
    for item in items:
        if item > 0:
            if item % 2 == 0 and item < 100:
                if item != 42:
                    total += item
    return total

def helper(flag):
    return 1 if flag else 0

def added_simple(val):
    return val * 2
'''


def test_measure_module_functions_counts_cc_and_nesting():
    res = measure_module_functions(BASE_SRC, filename="core.py")
    assert res["function_count"] == 2
    proc = next(f for f in res["functions"] if f["name"] == "process")
    assert proc["cyclomatic_complexity"] == 2
    assert proc["max_nesting"] == 1


def test_diff_complexity_detects_regression_improvement_and_addition():
    diff = diff_complexity(BASE_SRC, CAND_SRC, filename="core.py")
    assert diff["regressed_count"] == 1
    assert diff["regressed"][0]["name"] == "process"
    assert diff["regressed"][0]["cc_delta"] > 2
    assert diff["regressed"][0]["nesting_delta"] == 3
    assert diff["added_count"] == 1
    assert diff["added"][0]["name"] == "added_simple"


def test_check_complexity_gate_blocks_regression():
    gate = check_complexity_gate(BASE_SRC, CAND_SRC, filename="core.py")
    assert gate["passed"] is False
    rules = {b["rule"] for b in gate["breaches"]}
    assert "cc_delta_exceeded" in rules
    assert "nesting_delta_exceeded" in rules


def test_check_complexity_gate_passes_with_relaxed_thresholds():
    gate = check_complexity_gate(
        BASE_SRC,
        CAND_SRC,
        thresholds={"max_cc_delta": 10, "max_nesting_delta": 5},
    )
    assert gate["passed"] is True


def test_measure_handles_class_methods():
    src = """
class Service:
    def run(self, mode):
        if mode == 'a':
            return 1
        elif mode == 'b':
            return 2
        return 0
"""
    res = measure_module_functions(src)
    assert res["functions"][0]["name"] == "Service.run"
    assert res["functions"][0]["max_nesting"] == 1


def test_render_complexity_report_markdown():
    rep = render_complexity_report(BASE_SRC, CAND_SRC, filename="core.py")
    md = rep["markdown"]
    assert "# Complexity Delta Report: core.py" in md
    assert "FAIL" in md
    assert "`process`" in md


def test_validation_errors():
    with pytest.raises(ValueError, match="Syntax error"):
        measure_module_functions("def bad(:\n    return 1\n")
    with pytest.raises(ValueError, match="non-negative"):
        check_complexity_gate(BASE_SRC, BASE_SRC, thresholds={"max_cc_delta": -1})
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("measure_module_functions", {"source": BASE_SRC})
    assert res["function_count"] == 2
    assert PLUGIN_ID == "superai-py-complexity-diff"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "measure_module_functions",
        "diff_complexity",
        "check_complexity_gate",
        "render_complexity_report",
    }
