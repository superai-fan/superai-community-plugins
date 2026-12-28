"""Unit tests for shell-alias-port."""

from __future__ import annotations

import json
import pytest

from src.shell_alias_port import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_aliases,
    diff_alias_sets,
    handle_tool_call,
    main,
    parse_posix_aliases,
    render_shell_aliases,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-shell-alias-port"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_aliases",
        "render_shell_aliases",
        "parse_posix_aliases",
        "diff_alias_sets",
    }


def test_audit_aliases_clean() -> None:
    res = audit_aliases([
        {"name": "gs", "command": "git status -sb"},
        {"name": "ll", "command": "ls -la"},
    ])
    assert res["valid"] is True
    assert res["portability_score"] == 100


def test_audit_aliases_detects_collisions_and_portability() -> None:
    res = audit_aliases([
        {"name": "cd", "command": "echo nope"},
        {"name": "bad name", "command": ""},
        {"name": "dup", "command": "echo $1"},
        {"name": "dup", "command": "export FOO=1 && echo ok"},
    ])
    assert res["valid"] is False
    codes = {f["code"] for f in res["findings"]}
    assert {
        "SHADOWS_SHELL_BUILTIN",
        "INVALID_ALIAS_NAME",
        "EMPTY_COMMAND",
        "DUPLICATE_ALIAS",
        "POSITIONAL_ARG_IN_ALIAS",
        "PIPELINE_OR_CHAIN_IN_ALIAS",
        "BASH_EXPORT_IN_ALIAS",
    } <= codes


def test_render_shell_aliases_all_shells() -> None:
    specs = [
        {"name": "gs", "command": "git status -sb", "description": "Short status"},
        {"name": "mkcd", "command": "mkdir -p $1 && cd $1", "takes_args": True},
        {"name": "cd", "command": "bad"},
    ]
    bash_out = render_shell_aliases(specs, target_shell="bash")
    assert bash_out["rendered_count"] == 2
    assert "cd" in bash_out["skipped"]
    assert "alias gs='git status -sb'" in bash_out["script"]
    assert "mkcd() {" in bash_out["script"]

    fish_out = render_shell_aliases(specs, target_shell="fish")
    assert "alias gs 'git status -sb'" in fish_out["script"]
    assert "; and" in fish_out["script"]

    nu_out = render_shell_aliases(specs, target_shell="nu")
    assert "alias gs = git status -sb" in nu_out["script"]
    assert "def mkcd" in nu_out["script"]


def test_parse_posix_aliases() -> None:
    text = "# comment\nalias gs='git status -sb'\nalias ll=\"ls -la\"\nexport X=1\n"
    res = parse_posix_aliases(text)
    assert res["alias_count"] == 2
    assert res["unparsed_lines"] == [4]
    assert res["aliases"][0]["name"] == "gs"


def test_diff_alias_sets() -> None:
    base = [{"name": "gs", "command": "git status"}, {"name": "la", "command": "ls -a"}]
    target = [{"name": "gs", "command": "git status -sb"}, {"name": "gl", "command": "git log"}]
    res = diff_alias_sets(base, target)
    assert res["in_sync"] is False
    assert res["missing_in_target"] == ["la"]
    assert res["extra_in_target"] == ["gl"]
    assert res["changed"][0]["name"] == "gs"


def test_render_invalid_shell() -> None:
    with pytest.raises(ValueError):
        render_shell_aliases([], target_shell="unknown_shell")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("parse_posix_aliases", {"content": "alias a='ls'\n"})
    assert res["alias_count"] == 1
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
