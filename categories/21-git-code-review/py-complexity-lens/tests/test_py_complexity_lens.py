"""Unit tests for py_complexity_lens."""

from __future__ import annotations

import json
import pytest

from src.py_complexity_lens import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_python_complexity,
    compute_maintainability_index,
    detect_code_smells,
    generate_review_report,
    handle_tool_call,
    main,
)

SIMPLE_CODE = """
def add(a: int, b: int) -> int:
    return a + b
"""

COMPLEX_CODE = """
def process(items, mode, flag, limit, offset, strict, extra=None):
    if items is None:
        return []
    result = []
    for item in items:
        if mode == "a" and flag:
            if item > 0:
                if item < limit:
                    result.append(item)
        elif mode == "b":
            if item > 0:
                if item < limit:
                    result.append(item)
        else:
            if item == 0:
                continue
    return result
"""

SMELLY_CODE = """
def risky(data=[]):
    try:
        if data:
            return 1
        elif len(data) == 0:
            return 1
        else:
            return 1
    except ValueError:
        pass
    except:
        return -1
"""


def test_simple_function_complexity_grade_a() -> None:
    res = analyze_python_complexity(SIMPLE_CODE, filename="math_util.py")
    assert res["function_count"] == 1
    assert res["overall_grade"] == "A"
    fn = res["functions"][0]
    assert fn["name"] == "add"
    assert fn["cyclomatic"] == 1
    assert fn["cognitive"] == 0
    assert fn["parameters"] == 2
    assert fn["exceeds_threshold"] is False


def test_complex_function_nesting_and_cognitive() -> None:
    res = analyze_python_complexity(COMPLEX_CODE, cyclomatic_threshold=6, cognitive_threshold=8)
    fn = res["functions"][0]
    assert fn["name"] == "process"
    assert fn["cyclomatic"] >= 9
    assert fn["cognitive"] > 10
    assert fn["max_nesting"] >= 4
    assert fn["parameters"] == 7
    assert fn["exceeds_threshold"] is True
    assert "process" in res["hotspots"]


def test_class_method_self_excluded_from_param_count() -> None:
    code = """
class Service:
    def fetch(self, key, timeout=5):
        return key if timeout > 0 else None
"""
    res = analyze_python_complexity(code)
    fn = res["functions"][0]
    assert fn["name"] == "Service.fetch"
    assert fn["parameters"] == 2


def test_maintainability_index_orders_simple_above_complex() -> None:
    simple_mi = compute_maintainability_index(SIMPLE_CODE, filename="simple.py")
    complex_mi = compute_maintainability_index(COMPLEX_CODE, filename="complex.py")
    assert 0.0 <= simple_mi["maintainability_index"] <= 100.0
    assert 0.0 <= complex_mi["maintainability_index"] <= 100.0
    assert simple_mi["maintainability_index"] > complex_mi["maintainability_index"]
    assert simple_mi["halstead"]["vocabulary"] > 0


def test_detect_code_smells_mutable_default_and_except() -> None:
    res = detect_code_smells(SMELLY_CODE)
    rules = {s["rule"] for s in res["smells"]}
    assert "mutable_default_arg" in rules
    assert "silent_except_handler" in rules
    assert "bare_except" in rules
    assert "duplicate_branch" in rules
    assert res["severity_counts"]["error"] >= 2


def test_detect_code_smells_long_function_and_returns() -> None:
    lines = ["def verbose(a, b, c, d, e, f):"]
    for i in range(1, 10):
        lines.append(f"    if a == {i}:")
        lines.append(f"        return {i}")
    lines.append("    return 0")
    res = detect_code_smells("\n".join(lines), max_function_lines=10, max_params=5, max_returns=4)
    rules = {s["rule"] for s in res["smells"]}
    assert "too_many_parameters" in rules
    assert "long_function" in rules
    assert "excessive_returns" in rules


def test_generate_review_report_verdicts() -> None:
    ok_report = generate_review_report(SIMPLE_CODE, filename="ok.py")
    assert ok_report["verdict"] == "approve"
    assert "Static Review Report" in ok_report["markdown_report"]

    bad_report = generate_review_report(SMELLY_CODE, filename="bad.py")
    assert bad_report["verdict"] == "request_changes"
    assert "Code Smells" in bad_report["markdown_report"]


def test_syntax_error_and_invalid_inputs() -> None:
    with pytest.raises(ValueError, match="syntax error"):
        analyze_python_complexity("def broken(:\n    pass")
    with pytest.raises(ValueError):
        analyze_python_complexity("   ")
    with pytest.raises(ValueError):
        handle_tool_call("missing_tool", {})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-py-complexity-lens"
    assert len(TOOL_SPEC) == 4

    out = handle_tool_call("analyze_python_complexity", {"source": SIMPLE_CODE})
    assert out["overall_grade"] == "A"

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
