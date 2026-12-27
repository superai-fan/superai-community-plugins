"""Unit tests for cross-path-glob."""

from __future__ import annotations

import json
import pytest

from src.cross_path_glob import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_gitignore,
    detect_shadowed_rules,
    handle_tool_call,
    main,
    normalize_gitignore,
    simulate_glob_match,
)

BS = chr(92)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-cross-path-glob"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_gitignore",
        "simulate_glob_match",
        "detect_shadowed_rules",
        "normalize_gitignore",
    }


def test_audit_gitignore_clean() -> None:
    res = audit_gitignore("# Python artifacts\n__pycache__/\n*.pyc\n*.local\n")
    assert res["valid"] is True
    assert res["hygiene_score"] == 100


def test_audit_gitignore_detects_all_cross_os_issues() -> None:
    content = (
        "build/\r\n"
        "Build/\r\n"
        "build/\r\n"
        "!build/keep.txt\r\n"
        f"logs{BS}debug.log\r\n"
        "*.tmp \r\n"
        "CON.txt\r\n"
        "[unclosed\r\n"
    )
    res = audit_gitignore(content)
    assert res["valid"] is False
    codes = {f["code"] for f in res["findings"]}
    assert "CRLF_LINE_ENDINGS" in codes
    assert "CASE_SENSITIVITY_CONFLICT" in codes
    assert "DUPLICATE_RULE" in codes
    assert "SHADOWED_NEGATION" in codes
    assert "BACKSLASH_SEPARATOR" in codes
    assert "UNESCAPED_TRAILING_SPACE" in codes
    assert "WINDOWS_RESERVED_ARTIFACT" in codes
    assert "UNBALANCED_CHAR_CLASS" in codes


def test_simulate_glob_match_reports_cross_os_drift() -> None:
    res = simulate_glob_match(
        rules=["dist/", "*.tmp"],
        paths=["Dist/app.js", "dist/main.js", "src/cache.tmp", "src/app.py"],
    )
    assert res["path_count"] == 4
    assert res["drift_count"] == 1
    by_path = {r["path"]: r for r in res["results"]}
    assert by_path["Dist/app.js"]["posix_ignored"] is False
    assert by_path["Dist/app.js"]["windows_ignored"] is True
    assert by_path["Dist/app.js"]["cross_os_drift"] is True
    assert by_path["dist/main.js"]["posix_ignored"] is True
    assert by_path["src/app.py"]["windows_ignored"] is False


def test_simulate_glob_match_negation() -> None:
    res = simulate_glob_match(
        rules=["logs/*", "!logs/audit.log"],
        paths=["logs/app.log", "logs/audit.log"],
    )
    by_path = {r["path"]: r for r in res["results"]}
    assert by_path["logs/app.log"]["posix_ignored"] is True
    assert by_path["logs/audit.log"]["posix_ignored"] is False


def test_detect_shadowed_rules_finds_dup_negation_and_wildcard() -> None:
    res = detect_shadowed_rules(["logs/", "!logs/keep.log", "*.pyc", "*.pyc", "*", "foo.txt"])
    types = {item["type"] for item in res["issues"]}
    assert types == {"shadowed_negation", "duplicate", "redundant_under_wildcard"}


def test_normalize_gitignore_cleans_and_adds_baseline() -> None:
    raw = f"logs{BS}debug.log\r\nlogs/debug.log\r\n*.tmp\r\n"
    res = normalize_gitignore(raw, include_os_baseline=True)
    assert res["crlf_converted"] == 3
    assert res["slash_rewrites"] == 1
    assert res["removed_duplicates"] == 1
    assert "Thumbs.db" in res["normalized_content"]
    assert BS not in res["normalized_content"]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("detect_shadowed_rules", {"rules": ["*.log"]})
    assert res["issue_count"] == 0
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
