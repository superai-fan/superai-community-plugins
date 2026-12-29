"""Unit tests for py_sec_ast_lint."""

from __future__ import annotations

import json
import pytest

from src.py_sec_ast_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_exception_hygiene,
    check_weak_crypto_hints,
    handle_tool_call,
    lint_safe_coding,
    main,
    render_safe_coding_report,
)

SMELLY = """from math import *
import hashlib
import random

def handle(id, cache=[]):
    assert id is not None
    digest = hashlib.md5(b"demo").hexdigest()
    token = random.randint(1, 999)
    try:
        return digest + str(token)
    except ValueError:
        pass
    except:
        return ""
"""

CLEAN = """import hashlib

def digest_text(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
"""


def test_check_exception_hygiene_flags_bare_and_silent() -> None:
    res = check_exception_hygiene(SMELLY)
    rules = {f["rule"] for f in res["findings"]}
    assert "bare_except" in rules
    assert "silent_except_handler" in rules


def test_check_weak_crypto_hints() -> None:
    res = check_weak_crypto_hints(SMELLY)
    rules = {f["rule"] for f in res["findings"]}
    assert "weak_hash_algorithm" in rules
    assert "non_crypto_prng_hint" in rules


def test_lint_safe_coding_catches_all_rules() -> None:
    res = lint_safe_coding(SMELLY, filename="smelly.py", is_test_file=False)
    assert res["passed"] is False
    rules = {f["rule"] for f in res["findings"]}
    assert {
        "wildcard_import",
        "mutable_default_arg",
        "production_assert",
        "shadowed_builtin",
        "bare_except",
        "silent_except_handler",
        "weak_hash_algorithm",
    } <= rules


def test_test_file_skips_production_assert() -> None:
    code = "def test_ok():\n    assert 1 == 1\n"
    res = lint_safe_coding(code, is_test_file=True)
    assert res["passed"] is True
    assert res["info_count"] == 0


def test_clean_code_scores_100() -> None:
    res = lint_safe_coding(CLEAN)
    assert res["passed"] is True
    assert res["score"] == 100


def test_render_safe_coding_report() -> None:
    rep = render_safe_coding_report(SMELLY, filename="smelly.py")
    assert "FAIL" in rep["markdown"]
    assert "Findings" in rep["markdown"]


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError, match="Syntax error"):
        lint_safe_coding("def broken(:\n  pass")
    with pytest.raises(ValueError):
        lint_safe_coding("   ")
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-py-sec-ast-lint"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("lint_safe_coding", {"source": CLEAN})
    assert out["passed"] is True

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
