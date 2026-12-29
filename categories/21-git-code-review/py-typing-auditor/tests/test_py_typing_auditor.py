"""Unit tests for py_typing_auditor."""

from __future__ import annotations

import json
import pytest

from src.py_typing_auditor import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_modules_strictness,
    audit_typing_coverage,
    detect_any_usage,
    handle_tool_call,
    main,
    render_typing_report,
)

STRICT_MOD = """from __future__ import annotations

def add(a: int, b: int) -> int:
    return a + b

class Service:
    def fetch(self, key: str) -> str:
        return key
"""

LOOSE_MOD = """from typing import Any

def transform(data: dict, extra: Any):
    return data
"""


def test_audit_typing_coverage_strict_grade_a() -> None:
    res = audit_typing_coverage(STRICT_MOD, filename="strict.py")
    assert res["has_future_annotations"] is True
    assert res["param_coverage_pct"] == 100.0
    assert res["return_coverage_pct"] == 100.0
    assert res["combined_coverage_pct"] == 100.0
    assert res["strictness_grade"] == "A"
    assert res["untyped_functions"] == []


def test_audit_typing_coverage_loose_reports_gaps() -> None:
    res = audit_typing_coverage(LOOSE_MOD, filename="loose.py")
    assert res["has_future_annotations"] is False
    assert res["return_coverage_pct"] == 0.0
    assert res["any_count"] == 1
    assert res["bare_generic_count"] == 1
    assert res["untyped_functions"][0]["missing_return"] is True


def test_detect_any_usage_finds_nested_and_bare_generics() -> None:
    code = "def f(items: list, payload: dict[str, Any]) -> Any:\n    return items\n"
    res = detect_any_usage(code)
    assert res["any_count"] == 2
    assert res["bare_generic_count"] == 1


def test_audit_modules_strictness_ranks_worst_first() -> None:
    res = audit_modules_strictness({"strict.py": STRICT_MOD, "loose.py": LOOSE_MOD})
    assert res["module_count"] == 2
    assert res["modules"][0]["filename"] == "loose.py"
    assert res["modules"][1]["filename"] == "strict.py"


def test_render_typing_report_pass_and_fail() -> None:
    fail = render_typing_report({"loose.py": LOOSE_MOD}, min_coverage_pct=80.0)
    assert fail["passed"] is False
    assert "FAIL" in fail["markdown"]

    ok = render_typing_report({"strict.py": STRICT_MOD}, min_coverage_pct=90.0)
    assert ok["passed"] is True
    assert "PASS" in ok["markdown"]


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError, match="Syntax error"):
        audit_typing_coverage("def broken(:\n  pass")
    with pytest.raises(ValueError):
        audit_typing_coverage("   ")
    with pytest.raises(ValueError):
        audit_modules_strictness({})
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_self_and_cls_excluded_from_param_totals() -> None:
    code = "class Alpha:\n    def m(self, value: int) -> None:\n        return None\n"
    res = audit_typing_coverage(code)
    assert res["param_coverage_pct"] == 100.0


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-py-typing-auditor"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("audit_typing_coverage", {"source": STRICT_MOD})
    assert out["strictness_grade"] == "A"

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
