"""Unit tests for shell-profile-lint."""

from __future__ import annotations

import json
import pytest

from src.shell_profile_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_shell_profile,
    detect_duplicate_exports,
    estimate_startup_cost,
    handle_tool_call,
    main,
    normalize_profile_text,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-shell-profile-lint"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_shell_profile",
        "estimate_startup_cost",
        "detect_duplicate_exports",
        "normalize_profile_text",
    }


def test_audit_shell_profile_clean() -> None:
    rc = '# clean profile\nexport EDITOR="vim"\nexport PATH="${PATH}:/opt/tools/bin"\n'
    res = audit_shell_profile(rc, shell_type="bash")
    assert res["valid"] is True
    assert res["hygiene_score"] == 100


def test_audit_shell_profile_detects_crlf_dups_mnt_and_umask() -> None:
    rc = (
        "export FOO=$BAR\r\n"
        "export PATH=\"${PATH}:/opt/bin\"\r\n"
        "export PATH=\"${PATH}:/opt/bin\"\r\n"
        "alias ll='ls -la'\r\n"
        "alias ll='ls -lh'\r\n"
        "source /mnt/e/scripts/init.sh\r\n"
        "export VER=$(date)\r\n"
        "umask 000\r\n"
    )
    res = audit_shell_profile(rc, shell_type="auto")
    assert res["valid"] is False
    codes = {f["code"] for f in res["findings"]}
    assert "CRLF_LINE_ENDINGS" in codes
    assert "UNQUOTED_EXPORT_EXPANSION" in codes
    assert "DUPLICATE_PATH_APPEND" in codes
    assert "DUPLICATE_ALIAS" in codes
    assert "MNT_SOURCE_IN_PROFILE" in codes
    assert "COMMAND_SUBSTITUTION_AT_STARTUP" in codes
    assert "OVERLY_PERMISSIVE_UMASK" in codes


def test_audit_shell_profile_detects_zsh() -> None:
    res = audit_shell_profile("autoload -Uz compinit\ncompinit\nsetopt autocd\n")
    assert res["shell_type"] == "zsh"


def test_estimate_startup_cost_slow_and_fast() -> None:
    slow_rc = (
        "source $HOME/.nvm/nvm.sh\n"
        "source $HOME/miniconda3/etc/profile.d/conda.sh\n"
        "compinit\n"
        "source /mnt/e/tools/env.sh\n"
    )
    slow = estimate_startup_cost(slow_rc, base_ms=25)
    assert slow["rating"] == "slow"
    assert slow["estimated_total_ms"] >= 400
    assert slow["hook_count"] == 4

    fast = estimate_startup_cost("export LANG=C.UTF-8\n", base_ms=20)
    assert fast["rating"] == "fast"
    assert fast["estimated_total_ms"] == 20


def test_detect_duplicate_exports_across_files() -> None:
    res = detect_duplicate_exports([
        {
            "name": ".bashrc",
            "content": 'export NODE_ENV="dev"\nalias gs="git status"\nexport PATH="${PATH}:/opt/bin"\n',
        },
        {
            "name": ".profile",
            "content": 'export NODE_ENV="prod"\nalias gs="git status -sb"\nexport PATH="${PATH}:/opt/bin"\n',
        },
    ])
    assert res["duplicate_export_count"] == 1
    assert res["duplicate_alias_count"] == 1
    assert res["duplicate_path_count"] == 1


def test_normalize_profile_text_strips_crlf_and_dups() -> None:
    raw = (
        'export PATH="${PATH}:/opt/bin"\r\n'
        "\r\n\r\n\r\n"
        'export PATH="${PATH}:/opt/bin"\r\n'
        'export A="1"\r\n'
    )
    res = normalize_profile_text(raw, max_blank_lines=1)
    assert res["crlf_converted"] == 6
    assert res["removed_duplicate_path_lines"] == 1
    assert "\r" not in res["normalized_content"]
    assert res["normalized_content"].count("/opt/bin") == 1


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("estimate_startup_cost", {"content": "export X=1\n"})
    assert res["rating"] == "fast"
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    with pytest.raises(ValueError):
        audit_shell_profile("echo ok", shell_type="fish_unknown")
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
