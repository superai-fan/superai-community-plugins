"""Unit tests for wsl_path_escape."""

from __future__ import annotations

import json
import pytest

from src.wsl_path_escape import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_path_metachars,
    build_safe_argv,
    escape_path_posix,
    handle_tool_call,
    main,
    normalize_argv_paths,
)

BS = chr(92)


def test_escape_path_posix_spaces_unicode_and_dash() -> None:
    res = escape_path_posix(["/opt/my project/报告 (v1).md", "-rf.txt", "plain.txt"])
    assert res["count"] == 3
    assert res["items"][0]["needs_quoting"] is True
    assert res["items"][1]["dash_guarded"] is True
    assert res["items"][1]["normalized"] == "./-rf.txt"
    assert res["items"][2]["quoted"] == "plain.txt"


def test_escape_path_posix_normalizes_dynamic_backslashes() -> None:
    win_path = f"e:{BS}my app{BS}data file.txt"
    res = escape_path_posix([win_path])
    assert res["items"][0]["normalized"] == "e:/my app/data file.txt"
    assert "BACKSLASH_CHAR" in res["items"][0]["hazard_codes"]


def test_escape_path_posix_rejects_nul_byte() -> None:
    with pytest.raises(ValueError, match="NUL"):
        escape_path_posix(["/opt/bad\x00file"])


def test_build_safe_argv_quotes_and_double_dash() -> None:
    res = build_safe_argv(
        program="rg",
        args=["-weird pattern", "dir with space/a'b.txt"],
        insert_double_dash=True,
    )
    assert res["argv"][0] == "rg"
    assert res["argv"][1] == "--"
    assert json.loads(res["json_argv"]) == res["argv"]
    assert res["warnings"]


def test_build_safe_argv_rejects_control_chars_and_bad_program() -> None:
    with pytest.raises(ValueError, match="control character"):
        build_safe_argv("python3", ["line1\nline2"])
    with pytest.raises(ValueError, match="unexpected characters"):
        build_safe_argv("python3;whoami", [])


def test_audit_path_metachars_detects_hazards_and_non_nfc() -> None:
    decomposed = "cafe\u0301.txt"
    res = audit_path_metachars(["/opt/clean.txt", "/opt/a;b$(x).txt", decomposed, "/opt/nl\nfile"])
    assert res["status"] == "fail"
    assert res["error_count"] == 1
    assert res["results"][0]["safe_for_unquoted"] is True
    codes_meta = {h["code"] for h in res["results"][1]["hazards"]}
    assert "SHELL_METACHAR" in codes_meta
    codes_nfc = {h["code"] for h in res["results"][2]["hazards"]}
    assert "UNICODE_NON_NFC" in codes_nfc


def test_normalize_argv_paths_round_trip() -> None:
    win_arg = f"e:{BS}work{BS}app"
    to_wsl = normalize_argv_paths(["git", "-C", win_arg, "status"], target_os="wsl_mnt")
    assert to_wsl["argv"] == ["git", "-C", "/mnt/e/work/app", "status"]
    assert to_wsl["changed_indices"] == [2]
    to_win = normalize_argv_paths(to_wsl["argv"], target_os="win_slash")
    assert to_win["argv"] == ["git", "-C", "e:/work/app", "status"]
    with pytest.raises(ValueError, match="target_os must be one of"):
        normalize_argv_paths(["ls"], target_os="plan9")


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-wsl-path-escape"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("escape_path_posix", {"paths": ["a b"]})
    assert out["items"][0]["quoted"] == "'a b'"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
