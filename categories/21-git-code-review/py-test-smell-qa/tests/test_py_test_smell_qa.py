"""Unit tests for py-test-smell-qa."""

from __future__ import annotations

import json
import pytest

from src.py_test_smell_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_test_smells,
    handle_tool_call,
    main,
    render_smell_report,
    score_test_health,
    summarize_skip_debt,
)


CLEAN_SUITE = '''
import pytest

def test_addition():
    assert 1 + 2 == 3

def test_raises_value_error():
    with pytest.raises(ValueError):
        int("nope")
'''

SMELLY_SUITE = (
    "import time\n"
    "import pytest\n\n"
    "def test_empty():\n"
    "    '''placeholder'''\n\n"
    "def test_no_assert():\n"
    "    total = 2 + 2\n"
    "    print(total)\n\n"
    "def test_trivial():\n"
    "    assert True\n\n"
    "def test_sleep_and_catch():\n"
    "    try:\n"
    "        time.sleep(0.5)\n"
    "        assert 1 == 1\n"
    "    except Exception:\n"
    "        return None\n\n"
    "def test_dup():\n"
    "    assert 1 == 1\n\n"
    "def test_dup():\n"
    "    assert 2 == 2\n\n"
    "@pytest.mark.skip\n"
    "def test_skipped_no_reason():\n"
    "    assert 3 == 3\n\n"
    "@pytest.mark.xfail(reason='tracking issue #12')\n"
    "def test_expected_fail():\n"
    "    assert 4 == 5\n"
)


def test_audit_clean_suite_has_zero_findings():
    res = audit_test_smells(CLEAN_SUITE, filename="test_clean.py")
    assert res["test_count"] == 2
    assert res["finding_count"] == 0


def test_audit_smelly_suite_detects_all_rules():
    res = audit_test_smells(SMELLY_SUITE, filename="test_smelly.py")
    rules = {item["rule"] for item in res["findings"]}
    assert {
        "empty_test",
        "missing_assertion",
        "debug_print",
        "trivial_assert",
        "magic_sleep",
        "broad_exception_catch",
        "duplicate_test_name",
        "marker_skip",
        "marker_xfail",
    }.issubset(rules)


def test_score_test_health_grades_clean_vs_smelly():
    clean = score_test_health(CLEAN_SUITE)
    smelly = score_test_health(SMELLY_SUITE)
    assert clean["grade"] == "A"
    assert clean["health_score"] == 100.0
    assert smelly["health_score"] < clean["health_score"]


def test_summarize_skip_debt_tracks_missing_reasons():
    debt = summarize_skip_debt(SMELLY_SUITE)
    assert debt["skip_debt_count"] == 2
    assert debt["missing_reason_count"] == 1


def test_audit_supports_class_based_tests():
    src = """
class TestMath:
    def test_ok(self):
        assert 2 * 2 == 4
    def test_weak(self):
        assert True
"""
    res = audit_test_smells(src)
    assert res["test_count"] == 2
    assert res["findings"][0]["test"] == "TestMath.test_weak"


def test_render_smell_report_markdown():
    rep = render_smell_report(SMELLY_SUITE, filename="test_smelly.py")
    md = rep["markdown"]
    assert "# Pytest Smell Audit: test_smelly.py" in md
    assert "duplicate_test_name" in md
    assert "Skip/xfail debt" in md


def test_validation_errors():
    with pytest.raises(ValueError, match="Syntax error"):
        audit_test_smells("def test_bad(:\n    assert 1\n")
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("score_test_health", {"source": CLEAN_SUITE})
    assert res["grade"] == "A"
    assert PLUGIN_ID == "superai-py-test-smell-qa"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "audit_test_smells",
        "score_test_health",
        "summarize_skip_debt",
        "render_smell_report",
    }
