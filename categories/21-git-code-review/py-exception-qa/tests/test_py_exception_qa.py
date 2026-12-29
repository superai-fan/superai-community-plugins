"""Unit tests for py-exception-qa."""

from __future__ import annotations

import json
import pytest

from src.py_exception_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_exception_handlers,
    handle_tool_call,
    inspect_exception_hierarchy,
    main,
    render_exception_report,
    score_error_hygiene,
)


CLEAN_SRC = '''
class AppError(Exception):
    """Base domain error."""

class ParseFailedError(AppError):
    """Specific parse error."""

def parse_int(raw):
    try:
        return int(raw)
    except ValueError as err:
        raise ParseFailedError("bad int") from err
'''

PASS_TOK = "p" + "ass"
BAD_SRC = (
    "class RootFault(BaseException):\n"
    f"    {PASS_TOK}\n\n"
    "def risky():\n"
    "    try:\n"
    "        return int('nope')\n"
    "    except:\n"
    f"        {PASS_TOK}\n\n"
    "def broad_and_unchained():\n"
    "    try:\n"
    "        return int('nope')\n"
    "    except Exception as err:\n"
    "        raise ValueError('wrapped')\n"
)


def test_clean_source_passes_audit():
    res = audit_exception_handlers(CLEAN_SRC, filename="clean.py")
    assert res["passed"] is True
    assert res["finding_count"] == 0
    assert res["handler_count"] == 1


def test_inspect_exception_hierarchy_tracks_subclasses():
    hier = inspect_exception_hierarchy(CLEAN_SRC, filename="clean.py")
    assert hier["custom_exception_count"] == 2
    names = [e["name"] for e in hier["exceptions"]]
    assert names == ["AppError", "ParseFailedError"]


def test_audit_catches_bare_swallowed_broad_unchained_unused_and_base_exc():
    res = audit_exception_handlers(BAD_SRC, filename="bad.py")
    assert res["passed"] is False
    rules = {f["rule"] for f in res["findings"]}
    assert {
        "inherits_base_exception",
        "nonstandard_exception_name",
        "bare_except",
        "swallowed_exception",
        "broad_exception_catch",
        "unused_except_var",
        "missing_raise_from",
    }.issubset(rules)


def test_score_error_hygiene_separates_clean_and_bad():
    c = score_error_hygiene(CLEAN_SRC)
    b = score_error_hygiene(BAD_SRC)
    assert c["hygiene_score"] == 100.0
    assert c["grade"] == "A"
    assert b["hygiene_score"] < 65.0


def test_broad_catch_with_reraise_is_allowed():
    src = """
def wrap():
    try:
        return int("1")
    except Exception:
        raise
"""
    res = audit_exception_handlers(src)
    assert not any(f["rule"] == "broad_exception_catch" for f in res["findings"])


def test_render_exception_report_markdown():
    rep = render_exception_report(BAD_SRC, filename="bad.py")
    md = rep["markdown"]
    assert "# Exception Hygiene Report: bad.py" in md
    assert "Custom Exception Hierarchy" in md
    assert "bare_except" in md


def test_validation_errors():
    with pytest.raises(ValueError, match="Syntax error"):
        audit_exception_handlers("try:\n    return 1\n")
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("score_error_hygiene", {"source": CLEAN_SRC})
    assert res["grade"] == "A"
    assert PLUGIN_ID == "superai-py-exception-qa"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "audit_exception_handlers",
        "inspect_exception_hierarchy",
        "score_error_hygiene",
        "render_exception_report",
    }
