"""Unit tests for docstring_cov_qa."""

from __future__ import annotations

import json
import pytest

from src.docstring_cov_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_docstring_coverage,
    check_docstring_parity,
    handle_tool_call,
    main,
    render_docstring_report,
    suggest_docstring_stubs,
)

SAMPLE_SRC = '''"""Sample module."""

def add(a: int, b: int) -> int:
    """Add two numbers.

    Args:
        a: First integer.
        old_param: Stale param.
    """
    return a + b

class Worker:
    def run(self, task: str) -> str:
        return task
'''


def test_audit_docstring_coverage_counts() -> None:
    res = audit_docstring_coverage(SAMPLE_SRC, filename="sample.py")
    assert res["total_symbols"] == 4
    assert res["documented_count"] == 2
    assert res["coverage_pct"] == 50.0
    missing_syms = {m["symbol"] for m in res["missing"]}
    assert missing_syms == {"Worker", "Worker.run"}


def test_check_docstring_parity_flags_drift() -> None:
    res = check_docstring_parity(SAMPLE_SRC)
    assert res["all_in_sync"] is False
    rules = {i["rule"] for i in res["issues"]}
    assert "undocumented_arg" in rules
    assert "stale_documented_arg" in rules
    assert "missing_returns_section" in rules


def test_check_docstring_parity_clean_google_style() -> None:
    clean = '''"""Clean."""

def mul(a: int, b: int) -> int:
    """Multiply two numbers.

    Args:
        a: First value.
        b: Second value.

    Returns:
        Product of a and b.
    """
    return a * b
'''
    res = check_docstring_parity(clean)
    assert res["all_in_sync"] is True
    assert res["issue_count"] == 0


def test_suggest_docstring_stubs() -> None:
    res = suggest_docstring_stubs(SAMPLE_SRC)
    assert res["stub_count"] == 2
    run_stub = next(s for s in res["stubs"] if s["symbol"] == "Worker.run")
    assert "Args:" in run_stub["stub"]
    assert "task:" in run_stub["stub"]
    assert "Returns:" in run_stub["stub"]


def test_render_docstring_report_pass_and_fail() -> None:
    fail = render_docstring_report(SAMPLE_SRC, filename="sample.py", min_coverage_pct=80.0)
    assert fail["passed"] is False
    assert "FAIL" in fail["markdown"]
    assert "Missing Docstrings" in fail["markdown"]


def test_full_coverage_passes_report() -> None:
    src = '"""Mod."""\n\ndef ping():\n    """Return 1."""\n    return 1\n'
    rep = render_docstring_report(src, min_coverage_pct=100.0)
    assert rep["passed"] is True
    assert rep["coverage"]["coverage_pct"] == 100.0


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError, match="Syntax error"):
        audit_docstring_coverage("def broken(:\n  pass")
    with pytest.raises(ValueError):
        audit_docstring_coverage("   ")
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-docstring-cov-qa"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("audit_docstring_coverage", {"source": SAMPLE_SRC})
    assert out["total_symbols"] == 4

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
