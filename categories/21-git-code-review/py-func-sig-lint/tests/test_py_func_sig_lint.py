"""Unit tests for py-func-sig-lint."""

from __future__ import annotations

import json
import pytest

from src.py_func_sig_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_signatures,
    extract_signatures,
    handle_tool_call,
    main,
    render_signature_report,
    suggest_kwonly_refactor,
)


CLEAN_SRC = '''
def compute(value: int, *, verbose: bool = False, strict: bool = True) -> int:
    return value
'''

BAD_SRC = '''
def sync_data(src, dst, mode, dry_run=False, force=True, tags=[], limit=10):
    return src
'''


def test_clean_signature_passes():
    res = audit_signatures(CLEAN_SRC, filename="clean.py")
    assert res["passed"] is True
    assert res["finding_count"] == 0


def test_extract_signatures_handles_methods_without_counting_self():
    src = """
class Worker:
    def run(self, task: str, *, fast: bool = False) -> bool:
        return True
"""
    ext = extract_signatures(src)
    rec = ext["callables"][0]
    assert rec["name"] == "Worker.run"
    assert rec["positional_count"] == 1
    assert rec["kwonly_count"] == 1


def test_audit_catches_too_many_args_bool_trap_mutable_default_and_return_type():
    res = audit_signatures(BAD_SRC, filename="bad.py")
    assert res["passed"] is False
    rules = {f["rule"] for f in res["findings"]}
    assert {
        "too_many_positional_args",
        "too_many_params",
        "positional_bool_trap",
        "mutable_default_arg",
        "missing_return_annotation",
    }.issubset(rules)


def test_suggest_kwonly_refactor_promotes_options_and_replaces_mutable_default():
    ref = suggest_kwonly_refactor(BAD_SRC)
    assert ref["suggestion_count"] == 1
    sig = ref["suggestions"][0]["suggested_signature"]
    assert "*, " in sig
    assert "tags = None" in sig


def test_render_signature_report_markdown():
    rep = render_signature_report(BAD_SRC, filename="bad.py")
    md = rep["markdown"]
    assert "# Function Signature Audit: bad.py" in md
    assert "FAIL" in md
    assert "Suggested Keyword-Only Refactors" in md


def test_async_function_supported():
    src = "async def fetch(item: str) -> str:\n    return item\n"
    ext = extract_signatures(src)
    assert ext["callables"][0]["is_async"] is True


def test_validation_errors():
    with pytest.raises(ValueError, match="Syntax error"):
        extract_signatures("def broken(:\n    return 1\n")
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("audit_signatures", {"source": CLEAN_SRC})
    assert res["passed"] is True
    assert PLUGIN_ID == "superai-py-func-sig-lint"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "extract_signatures",
        "audit_signatures",
        "suggest_kwonly_refactor",
        "render_signature_report",
    }
