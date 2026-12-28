"""Unit tests for win_wsl_git_cfg."""

from __future__ import annotations

import json
import pytest

from src.win_wsl_git_cfg import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_gitconfig_snapshot,
    compare_win_wsl_gitconfigs,
    generate_recommended_gitconfig,
    handle_tool_call,
    main,
    parse_gitconfig_ini,
)


def test_parse_gitconfig_ini_sections_comments_and_duplicates() -> None:
    ini = """
    # top comment
    [core]
        autocrlf = input ; inline comment
        filemode = true
        filemode = false
    [branch "main"]
        remote = origin
    """
    parsed = parse_gitconfig_ini(ini)
    assert parsed["entries"]["core.autocrlf"] == "input"
    assert parsed["entries"]["core.filemode"] == "false"
    assert parsed["entries"]["branch.main.remote"] == "origin"
    assert parsed["duplicates"] == ["core.filemode"]


def test_audit_gitconfig_snapshot_windows_flags() -> None:
    ini = "[core]\n    autocrlf = true\n    longpaths = false\n    eol = crlf\n"
    res = audit_gitconfig_snapshot(ini, profile="windows")
    codes = {f["code"] for f in res["findings"]}
    assert res["status"] == "pass"
    assert "AUTOCRLF_TRUE_ON_SHARED_REPO" in codes
    assert "LONGPATHS_DISABLED" in codes
    assert "CORE_EOL_CRLF" in codes
    assert "FSCACHE_DISABLED" in codes


def test_audit_gitconfig_snapshot_wsl_drvfs_and_ext4() -> None:
    drvfs_res = audit_gitconfig_snapshot(
        "[core]\n    filemode = true\n    untrackedCache = false\n    fsmonitor = true\n",
        profile="wsl_drvfs",
    )
    drvfs_codes = {f["code"] for f in drvfs_res["findings"]}
    assert drvfs_res["status"] == "fail"
    assert "FILEMODE_TRUE_ON_DRVFS" in drvfs_codes
    assert "UNTRACKED_CACHE_OFF" in drvfs_codes
    assert "FSMONITOR_ON_DRVFS" in drvfs_codes

    ext4_res = audit_gitconfig_snapshot(
        "[core]\n    autocrlf = true\n    ignorecase = true\n    symlinks = false\n",
        profile="wsl_ext4",
    )
    ext4_codes = {f["code"] for f in ext4_res["findings"]}
    assert ext4_res["status"] == "fail"
    assert "AUTOCRLF_TRUE_ON_WSL" in ext4_codes
    assert "IGNORECASE_ON_EXT4" in ext4_codes
    assert "SYMLINKS_DISABLED_ON_LINUX" in ext4_codes


def test_compare_win_wsl_gitconfigs_detects_conflicts() -> None:
    win_ini = "[core]\n    autocrlf = true\n    eol = lf\n    symlinks = false\n"
    wsl_ini = "[core]\n    autocrlf = input\n    eol = lf\n    symlinks = true\n"
    diff = compare_win_wsl_gitconfigs(win_ini, wsl_ini)
    assert diff["status"] == "fail"
    assert diff["error_count"] == 2
    assert "core.eol" in diff["aligned_keys"]
    conflict_keys = {c["key"] for c in diff["conflicts"]}
    assert conflict_keys == {"core.autocrlf", "core.symlinks"}


def test_generate_recommended_gitconfig_scores_100() -> None:
    for profile in ("windows", "wsl_ext4", "wsl_drvfs"):
        rec = generate_recommended_gitconfig(profile=profile)
        assert rec["audit_status"] == "pass"
        assert rec["audit_score"] == 100


def test_invalid_profile_and_unknown_tool() -> None:
    with pytest.raises(ValueError, match="profile must be one of"):
        audit_gitconfig_snapshot("[core]\n", profile="solaris")
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown", {})


def test_handle_tool_call_parse_and_compare() -> None:
    parsed = handle_tool_call("parse_gitconfig_ini", {"ini_text": "[core]\n  quotepath = false\n"})
    assert parsed["entries"]["core.quotepath"] == "false"
    comp = handle_tool_call(
        "compare_win_wsl_gitconfigs",
        {"win_ini": "[core]\n  autocrlf = false\n", "wsl_ini": "[core]\n  autocrlf = input\n"},
    )
    assert comp["status"] == "pass"


def test_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-win-wsl-git-cfg"
    assert len(TOOL_SPEC) == 4
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
