"""Unit tests for test_cov_gap_map."""

from __future__ import annotations

import json
import pytest

from src.test_cov_gap_map import (
    PLUGIN_ID,
    TOOL_SPEC,
    find_changed_test_gaps,
    handle_tool_call,
    main,
    map_symbols_to_tests,
    rank_test_priorities,
    render_gap_report,
)

SOURCES = {
    "src/auth.py": (
        "def verify_token(tok, strict=True):\n"
        "    if not tok:\n"
        "        return False\n"
        "    if strict and len(tok) < 5:\n"
        "        return False\n"
        "    return True\n\n"
        "def _internal():\n"
        "    return 0\n\n"
        "def format_label(name):\n"
        "    return name.strip()\n"
    ),
    "src/client.py": (
        "class ApiClient:\n"
        "    def fetch(self, path):\n"
        "        return path\n"
    ),
}

TESTS = {
    "tests/test_auth.py": (
        "from src.auth import format_label\n"
        "def test_fmt():\n"
        "    assert format_label(' a ') == 'a'\n"
    )
}


def test_map_symbols_to_tests_coverage_counts() -> None:
    res = map_symbols_to_tests(SOURCES, TESTS)
    assert res["total_symbols"] == 4
    assert res["covered_symbols"] == 1
    assert res["uncovered_symbols"] == 3
    assert res["coverage_pct"] == 25.0


def test_map_symbols_include_private() -> None:
    res = map_symbols_to_tests(SOURCES, TESTS, include_private=True)
    names = {s["name"] for s in res["symbols"]}
    assert "_internal" in names


def test_find_changed_test_gaps_focuses_on_changed() -> None:
    res = find_changed_test_gaps(SOURCES, TESTS, changed_symbols=["verify_token", "format_label"])
    assert res["changed_checked"] == 2
    assert res["changed_gap_count"] == 1
    assert res["changed_coverage_pct"] == 50.0
    assert res["gaps"][0]["name"] == "verify_token"


def test_rank_test_priorities_puts_sensitive_branchy_first() -> None:
    res = rank_test_priorities(SOURCES, TESTS, top_n=5)
    assert res["priorities"][0]["name"] == "verify_token"
    assert res["priorities"][0]["priority"] == "high"
    assert res["priorities"][0]["suggested_test_name"] == "test_verify_token"


def test_render_gap_report_markdown() -> None:
    res = render_gap_report(SOURCES, TESTS, changed_symbols=["verify_token"])
    md = res["markdown"]
    assert "## Test Coverage Gap Report" in md
    assert "verify_token" in md
    assert "Changed Symbol Coverage" in md


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        map_symbols_to_tests({}, TESTS)
    with pytest.raises(ValueError, match="Syntax error"):
        map_symbols_to_tests({"bad.py": "def x(:\n  pass"}, TESTS)
    with pytest.raises(ValueError):
        rank_test_priorities(SOURCES, TESTS, top_n=0)
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_all_covered_reports_100_pct() -> None:
    res = map_symbols_to_tests(
        {"a.py": "def ping():\n    return 1\n"},
        {"test_a.py": "def test_p():\n    assert ping() == 1\n"},
    )
    assert res["coverage_pct"] == 100.0
    assert res["uncovered_symbols"] == 0


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-test-cov-gap-map"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("map_symbols_to_tests", {"sources": SOURCES, "tests": TESTS})
    assert out["total_symbols"] == 4

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
