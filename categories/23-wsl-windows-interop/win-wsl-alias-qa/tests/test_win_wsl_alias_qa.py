"""Unit tests for win_wsl_alias_qa."""

from __future__ import annotations

import json
import pytest

from src.win_wsl_alias_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_alias_map,
    detect_alias_cycles,
    diff_alias_maps,
    handle_tool_call,
    main,
    parse_alias_lines,
)

BS = chr(92)


def test_audit_alias_map_clean() -> None:
    res = audit_alias_map({"gs": "git status -sb", "ll": "ls -la"})
    assert res["status"] == "pass"
    assert res["score"] == 100
    assert res["findings"] == []


def test_audit_alias_map_flags_shadow_cycle_and_risky() -> None:
    win_target = f"e:{BS}tools{BS}app.exe"
    res = audit_alias_map(
        {
            "git": "git status",
            "a": "b foo",
            "b": "a bar",
            "nuke": "rm -rf /opt/temp",
            "winrun": "/mnt/e/tools/run.exe",
            "winbs": win_target,
        }
    )
    codes = {f["code"] for f in res["findings"]}
    assert res["status"] == "fail"
    assert "CORE_COMMAND_SHADOW" in codes
    assert "SELF_WRAPPING_ALIAS" in codes
    assert "ALIAS_CYCLE" in codes
    assert "UNSAFE_ALIAS_PATTERN" in codes
    assert "DRVFS_ALIAS_TARGET" in codes
    assert "WIN_BACKSLASH_TARGET" in codes


def test_audit_alias_map_allow_shadow() -> None:
    res = audit_alias_map({"ls": "ls --color=auto"}, allow_shadow=["ls"])
    codes = {f["code"] for f in res["findings"]}
    assert "CORE_COMMAND_SHADOW" not in codes


def test_parse_alias_lines_and_duplicates() -> None:
    parsed = parse_alias_lines(
        [
            "# comment",
            "alias ll='ls -la'",
            'alias gs="git status"',
            "alias ll='ls -l'",
            "export FOO=1",
        ]
    )
    assert parsed["alias_count"] == 2
    assert parsed["aliases"]["ll"] == "ls -l"
    assert parsed["duplicate_count"] == 1
    assert parsed["skipped_lines"] == [5]


def test_detect_alias_cycles_deep_and_command_bypass() -> None:
    res = detect_alias_cycles(
        {"a": "b", "b": "c", "c": "d", "ls": "command ls -la"},
        max_chain_depth=2,
    )
    assert res["status"] == "pass"
    assert res["deep_chains"][0]["alias"] == "a"
    assert res["deep_chains"][0]["depth"] == 3
    assert "ls" not in res["self_wrappers"]


def test_diff_alias_maps() -> None:
    diff = diff_alias_maps(
        {"gs": "git status", "old": "echo old"},
        {"gs": "git status -sb", "ll": "ls -la"},
    )
    assert diff["has_changes"] is True
    assert diff["added"] == {"ll": "ls -la"}
    assert diff["removed"] == {"old": "echo old"}
    assert diff["changed"] == {"gs": {"from": "git status", "to": "git status -sb"}}


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="positive integer"):
        detect_alias_cycles({"a": "b"}, max_chain_depth=0)
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-win-wsl-alias-qa"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("parse_alias_lines", {"lines": ["alias g='git'"]})
    assert out["aliases"] == {"g": "git"}
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
