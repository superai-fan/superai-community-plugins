"""Unit tests for wsl-path-lint-ci."""

from __future__ import annotations

import json
import pytest

from src.wsl_path_lint_ci import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_ci_jobs,
    audit_ci_script,
    check_path_literals,
    handle_tool_call,
    main,
    suggest_ci_fixes,
)

BS = chr(92)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-wsl-path-lint-ci"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_ci_script",
        "audit_ci_jobs",
        "check_path_literals",
        "suggest_ci_fixes",
    }


def test_audit_ci_script_clean() -> None:
    script = 'set -eu\ncd "$WORKSPACE_DIR" || exit 1\ncp "$SRC" "$DST"\n'
    res = audit_ci_script(script)
    assert res["valid"] is True
    assert res["hygiene_score"] == 100


def test_audit_ci_script_catches_all_hazards() -> None:
    script = (
        "rm -rf $BUILD_DIR\r\n"
        "cd /mnt/e/workspace/app\r\n"
        "cp e:/src/a.txt out/\r\n"
        f"ls dir{BS}file.txt\r\n"
        "cp $SRC $DST\r\n"
    )
    res = audit_ci_script(script)
    assert res["valid"] is False
    codes = {f["code"] for f in res["findings"]}
    assert {
        "CRLF_LINE_ENDINGS",
        "UNQUOTED_RM_TARGET",
        "HARDCODED_MNT_PATH",
        "UNGUARDED_CD",
        "HARDCODED_DRIVE_PATH",
        "BACKSLASH_PATH_JOIN",
        "UNQUOTED_VAR_PATH",
    } <= codes


def test_audit_ci_jobs() -> None:
    res = audit_ci_jobs([
        {"name": "ok", "script": "python3 -m pytest -q\n"},
        {"name": "bad", "script": "rm -rf $OUT\n"},
    ])
    assert res["job_count"] == 2
    assert res["passed_count"] == 1
    assert res["failed_count"] == 1
    assert res["all_valid"] is False


def test_check_path_literals() -> None:
    script = "cd /mnt/e/proj\ncp e:/data/a.csv /srv/out/a.csv\n"
    res = check_path_literals(script)
    assert res["literal_count"] == 3
    kinds = {lit["kind"] for lit in res["literals"]}
    assert kinds == {"wsl_mnt", "windows_drive", "native_posix"}


def test_suggest_ci_fixes() -> None:
    res = suggest_ci_fixes("rm -rf $TMP_DIR\n")
    assert res["suggestion_count"] >= 1
    assert any(s["code"] == "UNQUOTED_RM_TARGET" for s in res["suggestions"])


def test_audit_ci_script_ignores_comments() -> None:
    res = audit_ci_script("# rm -rf $BAD\necho ok\n")
    assert res["valid"] is True


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("check_path_literals", {"script": "ls /srv/app\n"})
    assert res["literal_count"] == 1
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
