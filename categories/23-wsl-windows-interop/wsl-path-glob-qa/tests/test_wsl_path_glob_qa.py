"""Unit tests for wsl_path_glob_qa."""

from __future__ import annotations

import json
import pytest

from src.wsl_path_glob_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_glob_ruleset,
    diff_glob_patterns,
    handle_tool_call,
    lint_glob_syntax,
    main,
    match_glob_cross_os,
)

BS = chr(92)


def test_match_glob_cross_os_detects_case_drift() -> None:
    res = match_glob_cross_os(
        "src/**/*.py",
        ["src/app.py", "src/sub/mod.py", "SRC/extra.py", "tests/test_a.py"],
    )
    assert res["posix_count"] == 2
    assert res["windows_count"] == 3
    assert res["case_drift_files"] == ["SRC/extra.py"]
    assert res["has_case_drift"] is True


def test_match_glob_cross_os_char_class_and_question() -> None:
    res = match_glob_cross_os("docs/part[12].?", ["docs/part1.a", "docs/part2.b", "docs/part3.a"])
    assert res["posix_matches"] == ["docs/part1.a", "docs/part2.b"]


def test_audit_glob_ruleset_clean() -> None:
    res = audit_glob_ruleset(
        include=["src/**/*.py"],
        exclude=["**/__init__.py"],
        files=["src/app.py", "src/__init__.py"],
        expected_matches=["src/app.py"],
    )
    assert res["status"] == "pass"
    assert res["final_posix"] == ["src/app.py"]
    assert res["score"] == 100


def test_audit_glob_ruleset_flags_dead_drift_and_missed() -> None:
    res = audit_glob_ruleset(
        include=["src/**/*.py", "missing/*.rs"],
        exclude=["unused/*.md"],
        files=["src/a.py", "SRC/b.py"],
        expected_matches=["src/a.py", "SRC/b.py"],
    )
    codes = {f["code"] for f in res["findings"]}
    assert res["status"] == "fail"
    assert "DEAD_INCLUDE_PATTERN" in codes
    assert "CASE_DRIFT_INCLUDE" in codes
    assert "UNUSED_EXCLUDE_PATTERN" in codes
    assert "EXPECTED_FILE_MISSED" in codes


def test_diff_glob_patterns() -> None:
    diff = diff_glob_patterns(
        "src/*.py",
        "src/**/*.py",
        ["src/a.py", "src/sub/b.py", "README.md"],
    )
    assert diff["common"] == ["src/a.py"]
    assert diff["added"] == ["src/sub/b.py"]
    assert diff["removed"] == []


def test_lint_glob_syntax_flags_hazards() -> None:
    bs_pat = f"src{BS}**{BS}*.py"
    rep = lint_glob_syntax([bs_pat, "/abs/*.py", "../up/*.py", "bad/[abc.py", "a/***/b"])
    codes = {f["code"] for f in rep["findings"]}
    assert rep["status"] == "fail"
    assert "BACKSLASH_IN_GLOB" in codes
    assert "ABSOLUTE_GLOB_PATTERN" in codes
    assert "TRAVERSAL_IN_GLOB" in codes
    assert "UNCLOSED_CHAR_CLASS" in codes
    assert "REDUNDANT_TRIPLE_STAR" in codes


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        match_glob_cross_os("", ["a"])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-wsl-path-glob-qa"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("diff_glob_patterns", {"pattern_a": "*.py", "pattern_b": "*.md", "files": ["a.py", "b.md"]})
    assert out["added"] == ["b.md"]
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
