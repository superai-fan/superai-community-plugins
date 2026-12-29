"""Unit tests for win_wsl_shell_qa."""

from __future__ import annotations

import json
import pytest

from src.win_wsl_shell_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_env_exports,
    diff_env_export_maps,
    handle_tool_call,
    lint_raw_export_lines,
    main,
    render_safe_exports,
)

BS = chr(92)


def test_audit_env_exports_clean() -> None:
    res = audit_env_exports({"APP_MODE": "dev", "LOG_LEVEL": "info"})
    assert res["status"] == "pass"
    assert res["score"] == 100
    assert res["findings"] == []


def test_audit_env_exports_flags_collisions_and_hazards() -> None:
    win_val = f"e:{BS}tools{BS}bin"
    res = audit_env_exports(
        {
            "APP_NAME": "my app",
            "app_name": "dup",
            "BAD-KEY": "1",
            "MULTI": "a\nb",
            "META": "x;y",
            "WIN_DIR": win_val,
        }
    )
    codes = {f["code"] for f in res["findings"]}
    assert res["status"] == "fail"
    assert "CASE_COLLISION_KEY" in codes
    assert "INVALID_IDENTIFIER" in codes
    assert "MULTILINE_OR_CONTROL_VALUE" in codes
    assert "SHELL_META_IN_VALUE" in codes
    assert "WIN_BACKSLASH_VALUE" in codes
    assert "VALUE_NEEDS_QUOTING" in codes


def test_render_safe_exports_quotes_special_chars() -> None:
    out = render_safe_exports({"GREETING": "it's ok", "MODE": "prod"})
    assert out["line_count"] == 2
    assert "export GREETING='it'\"'\"'s ok'" in out["snippet"]
    assert "export MODE=prod" in out["snippet"]


def test_render_safe_exports_rejects_bad_identifier_and_newline() -> None:
    with pytest.raises(ValueError, match="invalid env identifier"):
        render_safe_exports({"9BAD": "x"})
    with pytest.raises(ValueError, match="newline"):
        render_safe_exports({"OK": "line1\nline2"})


def test_lint_raw_export_lines() -> None:
    rep = lint_raw_export_lines(
        [
            "# comment",
            "export FOO=hello world",
            "export BAR=$BAZ",
            "export BAR='ok'",
            "not an export",
        ]
    )
    codes = {f["code"] for f in rep["findings"]}
    assert rep["status"] == "fail"
    assert "UNQUOTED_WHITESPACE" in codes
    assert "UNQUOTED_EXPANSION" in codes
    assert "DUPLICATE_EXPORT_KEY" in codes
    assert "MALFORMED_EXPORT_LINE" in codes


def test_diff_env_export_maps_detects_case_drift() -> None:
    diff = diff_env_export_maps(
        {"API_URL": "http://localhost:3000", "OLD": "1"},
        {"api_url": "http://localhost:3001", "NEW": "2"},
    )
    assert diff["has_changes"] is True
    assert diff["case_drifts"] == [{"base_key": "API_URL", "target_key": "api_url"}]
    assert diff["removed"] == {"API_URL": "http://localhost:3000", "OLD": "1"}


def test_handle_tool_call_and_errors() -> None:
    out = handle_tool_call("render_safe_exports", {"exports": {"A": "1"}, "include_export_prefix": False})
    assert out["lines"] == ["A=1"]
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-win-wsl-shell-qa"
    assert len(TOOL_SPEC) == 4
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
