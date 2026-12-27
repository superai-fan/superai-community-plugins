"""Unit tests for dead_code_finder."""

from __future__ import annotations

import json
import pytest

from src.dead_code_finder import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_dead_code,
    find_dead_private_symbols,
    find_unreachable_code,
    find_unused_imports,
    handle_tool_call,
    main,
)

MESSY_CODE = """from __future__ import annotations
import os
import json
from math import sqrt

def _unused_helper():
    return 42

def _used_helper():
    return 7

def compute(id):
    list = [1, 2, 3]
    val = _used_helper() + len(list) + json.loads("1")
    return val
    dead_var = 99
"""


def test_find_unused_imports_honors_future_and_flags_others() -> None:
    res = find_unused_imports(MESSY_CODE)
    names = {item["name"] for item in res["unused_imports"]}
    assert names == {"os", "sqrt"}
    assert "json" not in names
    assert "annotations" not in names


def test_find_unused_imports_respects_dunder_all() -> None:
    code = 'import math\n__all__ = ["math"]\n'
    res = find_unused_imports(code)
    assert res["unused_count"] == 0


def test_find_unreachable_code_after_return_and_raise() -> None:
    code = (
        "def f(flag):\n"
        "    if flag:\n"
        "        raise ValueError('bad')\n"
        "        y = 1\n"
        "    return 2\n"
        "    z = 3\n"
    )
    res = find_unreachable_code(code)
    assert res["unreachable_count"] == 2
    assert {item["after_kind"] for item in res["unreachable"]} == {"raise", "return"}


def test_find_dead_private_symbols() -> None:
    res = find_dead_private_symbols(MESSY_CODE)
    assert res["dead_count"] == 1
    assert res["dead_symbols"][0]["name"] == "_unused_helper"


def test_audit_dead_code_detects_shadowed_builtins() -> None:
    res = audit_dead_code(MESSY_CODE, filename="messy.py")
    assert res["clean"] is False
    shadow_vars = {s["variable"] for s in res["shadowed_builtins"]}
    assert {"id", "list"} <= shadow_vars
    assert res["total_issues"] >= 6


def test_clean_code_reports_zero_issues() -> None:
    code = "def greet(name: str) -> str:\n    return f'hello {name}'\n"
    res = audit_dead_code(code)
    assert res["clean"] is True
    assert res["total_issues"] == 0


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError, match="Syntax error"):
        find_unused_imports("def broken(:\n  pass")
    with pytest.raises(ValueError):
        audit_dead_code("   ")
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-dead-code-finder"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("find_unreachable_code", {"source": "def f():\n    return 1\n    x = 2\n"})
    assert out["unreachable_count"] == 1

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
