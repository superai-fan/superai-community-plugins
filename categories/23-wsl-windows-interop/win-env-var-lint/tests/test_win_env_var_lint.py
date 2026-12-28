"""Unit tests for win-env-var-lint."""

from __future__ import annotations

import json
import pytest

from src.win_env_var_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_var_expansions,
    check_declared_vars,
    convert_var_syntax,
    extract_referenced_vars,
    handle_tool_call,
    main,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-win-env-var-lint"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_var_expansions",
        "extract_referenced_vars",
        "convert_var_syntax",
        "check_declared_vars",
    }


def test_audit_var_expansions_clean() -> None:
    res = audit_var_expansions('echo "${APP_MODE:-dev}"\n', target_os="posix")
    assert res["valid"] is True
    assert res["hygiene_score"] == 100


def test_audit_var_expansions_detects_mixed_and_unquoted() -> None:
    content = "echo %APP_ROOT% $BUILD_OUT ${LOG_DIR}\necho ${BROKEN\n"
    res = audit_var_expansions(content, target_os="auto")
    assert res["valid"] is False
    codes = {f["code"] for f in res["findings"]}
    assert {
        "MIXED_EXPANSION_STYLES",
        "UNBALANCED_BRACE_EXPANSION",
        "MISSING_DEFAULT_OR_GUARD",
        "UNQUOTED_EXPANSION",
        "UNQUOTED_BARE_VAR",
    } <= codes


def test_audit_target_os_mismatch() -> None:
    assert audit_var_expansions("echo %APP_ROOT%\n", target_os="posix")["valid"] is False
    assert audit_var_expansions('echo "${APP_ROOT}"\n', target_os="windows")["valid"] is False


def test_extract_referenced_vars() -> None:
    res = extract_referenced_vars("echo %A% ${B:-1} $C\n")
    assert res["win_percent"] == ["A"]
    assert res["posix_braced"] == ["B"]
    assert res["posix_bare"] == ["C"]
    assert res["total_unique"] == 3


def test_convert_var_syntax() -> None:
    p = convert_var_syntax("echo %APP_ROOT%/bin $MODE\n", target_style="posix_braced")
    assert "${APP_ROOT}" in p["converted_content"]
    assert "${MODE}" in p["converted_content"]

    w = convert_var_syntax("echo ${APP_ROOT:-/srv}/bin $MODE\n", target_style="win_percent")
    assert "%APP_ROOT%" in w["converted_content"]
    assert "%MODE%" in w["converted_content"]


def test_check_declared_vars() -> None:
    res = check_declared_vars("echo ${APP_MODE} ${MISSING}\n", declared=["APP_MODE", "UNUSED"])
    assert res["valid"] is False
    assert res["undeclared_vars"] == ["MISSING"]
    assert res["unused_declared_vars"] == ["UNUSED"]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("extract_referenced_vars", {"content": "echo $FOO\n"})
    assert res["all_vars"] == ["FOO"]
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    with pytest.raises(ValueError):
        convert_var_syntax("x", target_style="fish")
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
