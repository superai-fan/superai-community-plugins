"""Unit tests for code-magic-nums."""

from __future__ import annotations

import json
import pytest

from src.code_magic_nums import (
    PLUGIN_ID,
    TOOL_SPEC,
    group_repeated_literals,
    handle_tool_call,
    main,
    render_magic_report,
    scan_magic_numbers,
    suggest_named_constants,
)


CLEAN_SRC = '''
from enum import IntEnum

MAX_RETRIES = 5
TIMEOUT_SECONDS = 3600

class Code(IntEnum):
    OK = 200
    MISSING = 404

def get_item(items):
    return items[3]
'''

MAGIC_SRC = '''
def evaluate(elapsed, status, count):
    if elapsed > 3600:
        return 429
    if status == 429:
        return 429
    return count * 7
'''


def test_clean_module_skips_constants_enums_and_indexes():
    res = scan_magic_numbers(CLEAN_SRC, filename="clean.py", ignore_indexes=True)
    assert res["finding_count"] == 0
    assert res["passed"] is True


def test_scan_magic_numbers_detects_repeated_and_known_values():
    res = scan_magic_numbers(MAGIC_SRC, filename="logic.py")
    assert res["passed"] is False
    values = {f["value"] for f in res["findings"]}
    assert {3600, 429, 7}.issubset(values)
    hit_429 = next(f for f in res["findings"] if f["value"] == 429)
    assert hit_429["occurrences"] == 3
    assert hit_429["severity"] == "high"


def test_group_repeated_literals_finds_429():
    grp = group_repeated_literals(MAGIC_SRC, min_occurrences=2)
    assert grp["group_count"] == 1
    assert grp["groups"][0]["value"] == 429
    assert grp["groups"][0]["count"] == 3


def test_suggest_named_constants_uses_semantic_hints():
    sug = suggest_named_constants(MAGIC_SRC)
    decls = {s["value"]: s["suggested_name"] for s in sug["suggestions"]}
    assert decls[3600] == "SECONDS_PER_HOUR"
    assert decls[429] == "HTTP_TOO_MANY"


def test_render_magic_report_markdown():
    rep = render_magic_report(MAGIC_SRC, filename="logic.py")
    md = rep["markdown"]
    assert "# Magic Numbers Audit: logic.py" in md
    assert "SECONDS_PER_HOUR" in md
    assert "NEEDS_REFACTOR" in md


def test_custom_allowed_numbers_suppresses_value():
    res = scan_magic_numbers("def f():\n    return 7\n", allowed_numbers=[7])
    assert res["finding_count"] == 0


def test_validation_errors():
    with pytest.raises(ValueError, match="Syntax error"):
        scan_magic_numbers("def bad(:\n    return 1\n")
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("suggest_named_constants", {"source": MAGIC_SRC})
    assert res["suggestion_count"] >= 3
    assert PLUGIN_ID == "superai-code-magic-nums"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "scan_magic_numbers",
        "group_repeated_literals",
        "suggest_named_constants",
        "render_magic_report",
    }
