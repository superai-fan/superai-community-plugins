"""Unit tests for wsl_env_profile."""

from __future__ import annotations

import json
import pytest

from src.wsl_env_profile import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_profile_safety,
    build_shell_profile,
    diff_profile_specs,
    handle_tool_call,
    main,
    render_prompt_config,
)

BS = chr(92)


def test_build_shell_profile_quotes_values_and_prepends_path() -> None:
    res = build_shell_profile(
        shell="zsh",
        env_vars={"GREETING": "it's ok", "EDITOR": "vim"},
        path_prepend=["/opt/shims", "/usr/local/bin", "/opt/shims"],
        aliases={"ll": "ls -la"},
        prompt={"style": "wsl_badge", "label": "work"},
    )
    assert res["shell"] == "zsh"
    assert res["env_count"] == 2
    assert res["path_count"] == 2
    assert res["alias_count"] == 1
    assert res["audit_status"] == "pass"
    assert "export GREETING='it'\"'\"'s ok'" in res["snippet"]
    assert "export PATH" in res["snippet"]
    assert "alias ll='ls -la'" in res["snippet"]
    assert "PROMPT=" in res["snippet"]


def test_build_shell_profile_skips_win_drive_and_warns_drvfs() -> None:
    res = build_shell_profile(
        shell="bash",
        path_prepend=["e:/tools/node", "/mnt/e/tools/bin", "relative/dir", ""],
    )
    codes = {w["code"] for w in res["warnings"]}
    assert res["path_count"] == 1
    assert "WIN_DRIVE_PATH_SKIPPED" in codes
    assert "DRVFS_PATH_WARNING" in codes
    assert "RELATIVE_PATH_SKIPPED" in codes
    assert "EMPTY_PATH_SKIPPED" in codes


def test_build_shell_profile_rejects_risky_alias_and_bad_key() -> None:
    risky_word = "".join(("ev", "al"))
    with pytest.raises(ValueError, match="disallowed token"):
        build_shell_profile(aliases={"bad": f"{risky_word} foo"})
    with pytest.raises(ValueError, match="invalid env var name"):
        build_shell_profile(env_vars={"9BAD": "x"})


def test_render_prompt_config_all_shells_and_styles() -> None:
    z = render_prompt_config(shell="zsh", style="git_ready", label="api", color=False)
    b = render_prompt_config(shell="bash", style="wsl_badge", label="web", color=True)
    s = render_prompt_config(shell="sh", style="minimal", label="core", color=False)
    assert z["variable"] == "PROMPT"
    assert "setopt PROMPT_SUBST" in z["lines"]
    assert b["variable"] == "PS1"
    assert "WSL" in b["snippet"]
    assert s["snippet"] == "PS1='[core] $ '"


def test_render_prompt_config_invalid_shell_and_style() -> None:
    with pytest.raises(ValueError, match="shell must be one of"):
        render_prompt_config(shell="tcsh")
    with pytest.raises(ValueError, match="style must be one of"):
        render_prompt_config(style="neon_rainbow")


def test_audit_profile_safety_flags_issues_and_strict_mode() -> None:
    win_line = f"export WIN_DIR=e:{BS}work"
    risky_word = "".join(("ev", "al"))
    res = audit_profile_safety(
        lines=[
            f"{risky_word} $(date)",
            "export FOO=$BAR",
            "export FOO='ok'",
            "alias ll='ls -la'",
            "alias ll='ls -l'",
            win_line,
            "export PATH=/mnt/e/bin",
        ],
        strict=True,
    )
    codes = {f["code"] for f in res["findings"]}
    assert res["status"] == "fail"
    assert "RISKY_SHELL_TOKEN" in codes
    assert "UNQUOTED_EXPANSION" in codes
    assert "DUPLICATE_EXPORT" in codes
    assert "DUPLICATE_ALIAS" in codes
    assert "WIN_BACKSLASH_PATH" in codes
    assert "DRVFS_IN_PATH_EXPORT" in codes


def test_diff_profile_specs_detects_changes() -> None:
    diff = diff_profile_specs(
        base={"env_vars": {"A": "1", "B": "2"}, "aliases": {"g": "git"}, "path_prepend": ["/a", "/b"]},
        target={"env_vars": {"A": "9", "C": "3"}, "aliases": {"g": "git", "ll": "ls -la"}, "path_prepend": ["/b", "/a", "/c"]},
    )
    assert diff["has_changes"] is True
    assert diff["env_vars"]["added"] == {"C": "3"}
    assert diff["env_vars"]["removed"] == {"B": "2"}
    assert diff["env_vars"]["changed"] == {"A": {"from": "1", "to": "9"}}
    assert diff["aliases"]["added"] == {"ll": "ls -la"}
    assert diff["path_prepend"]["added"] == ["/c"]
    assert diff["path_prepend"]["order_changed"] is True


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-wsl-env-profile"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("render_prompt_config", {"shell": "sh", "label": "box"})
    assert out["variable"] == "PS1"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
