"""Unit tests for wsl_path_env_sync."""

from __future__ import annotations

import json
import pytest

from src.wsl_path_env_sync import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_wslenv_sync,
    build_wslenv_string,
    diff_host_wsl_envs,
    handle_tool_call,
    main,
    parse_wslenv_spec,
)


def test_parse_wslenv_spec_valid() -> None:
    res = parse_wslenv_spec("APP_ROOT/p:TOOL_DIRS/l/u:WIN_ONLY/w")
    assert res["status"] == "pass"
    assert res["entry_count"] == 3
    assert res["entries"][1]["flags"] == ["l", "u"]
    assert res["entries"][2]["direction"] == "wsl_to_win"


def test_parse_wslenv_spec_flags_conflicts_and_bad_flags() -> None:
    res = parse_wslenv_spec("BAD/p/l:DIR/u/w:ODD/z:DUP:DUP:")
    codes = {f["code"] for f in res["findings"]}
    assert res["status"] == "fail"
    assert "CONFLICTING_PATH_FLAGS" in codes
    assert "CONFLICTING_DIRECTION_FLAGS" in codes
    assert "UNKNOWN_WSLENV_FLAG" in codes
    assert "DUPLICATE_WSLENV_VAR" in codes
    assert "EMPTY_WSLENV_ENTRY" in codes


def test_audit_wslenv_sync_detects_missing_flags_and_vars() -> None:
    res = audit_wslenv_sync(
        wslenv="APP_ROOT:EXTRA_DIRS:MISSING_HOST/u:FLAGGED_STR/p",
        host_env={"APP_ROOT": "e:/workspace/app", "EXTRA_DIRS": "e:/a;e:/b", "FLAGGED_STR": "hello"},
        wsl_env={"APP_ROOT": "/mnt/e/workspace/app"},
    )
    codes = {f["code"] for f in res["findings"]}
    assert res["status"] == "pass"
    assert "MISSING_PATH_FLAG" in codes
    assert "MISSING_LIST_PATH_FLAG" in codes
    assert "MISSING_HOST_SOURCE_VAR" in codes
    assert "UNEXPECTED_PATH_FLAG" in codes


def test_audit_wslenv_sync_clean() -> None:
    res = audit_wslenv_sync(
        wslenv="APP_ROOT/p",
        host_env={"APP_ROOT": "e:/workspace/app"},
        wsl_env={"APP_ROOT": "/mnt/e/workspace/app"},
    )
    assert res["status"] == "pass"
    assert res["score"] == 100


def test_diff_host_wsl_envs() -> None:
    diff = diff_host_wsl_envs(
        {"SAME": "1", "MODE": "win", "API_URL": "http://localhost:3000"},
        {"SAME": "1", "MODE": "wsl", "api_url": "http://localhost:3000", "WSL_ONLY": "x"},
    )
    assert diff["aligned_count"] == 1
    assert diff["changed"] == {"MODE": {"host": "win", "wsl": "wsl"}}
    assert diff["case_drifts"] == [{"host_key": "API_URL", "wsl_key": "api_url"}]


def test_build_wslenv_string_and_dedup() -> None:
    out = build_wslenv_string(
        [
            {"name": "APP_ROOT", "flags": ["u", "p"]},
            {"name": "app_root", "flags": ["p"]},
            {"name": "LIB_DIRS", "flags": ["l"]},
        ]
    )
    assert out["entry_count"] == 2
    assert out["wslenv"] == "APP_ROOT/p/u:LIB_DIRS/l"


def test_build_wslenv_string_rejects_conflicts() -> None:
    with pytest.raises(ValueError, match="conflicting"):
        build_wslenv_string([{"name": "X", "flags": ["p", "l"]}])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-wsl-path-env-sync"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("parse_wslenv_spec", {"wslenv": "FOO/p"})
    assert out["status"] == "pass"
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
