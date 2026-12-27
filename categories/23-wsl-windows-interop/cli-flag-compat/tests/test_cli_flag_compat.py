"""Unit tests for cli-flag-compat."""

from __future__ import annotations

import json
import pytest

from src.cli_flag_compat import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_portability,
    handle_tool_call,
    lookup_flag_rule,
    main,
    matrix_compat_score,
    suggest_rewrites,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-cli-flag-compat"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_portability",
        "suggest_rewrites",
        "matrix_compat_score",
        "lookup_flag_rule",
    }


def test_audit_portability_clean_posix_script() -> None:
    script = "#!/bin/sh\nprintf '%s\\n' \"ok\"\n[ -f \"app.py\" ] && ls app.py\n"
    res = audit_portability(script, target="all")
    assert res["portable"] is True
    assert res["portability_score"] == 100


def test_audit_portability_catches_gnu_flags_and_crlf() -> None:
    script = (
        "sed -i 's/a/b/' file.txt\r\n"
        "date -d 'yesterday' +%F\r\n"
        "grep -P '\\d+' app.log\r\n"
        "readlink -f ./app\r\n"
        "xargs -r rm\r\n"
        "stat -c %s file.txt\r\n"
        "[[ -n \"$FOO\" ]] && echo -e \"hi\\n\"\r\n"
    )
    res = audit_portability(script, target="all")
    assert res["portable"] is False
    ids = {f["rule_id"] for f in res["findings"]}
    assert {
        "crlf_endings",
        "sed_in_place",
        "date_gnu_d",
        "grep_pcre",
        "readlink_f",
        "xargs_r",
        "stat_c",
        "bash_double_bracket",
        "echo_e",
    } <= ids


def test_audit_portability_target_filtering() -> None:
    script = "sed -i 's/a/b/' f.txt\n"
    assert audit_portability(script, target="gnu_linux")["portable"] is True
    assert audit_portability(script, target="bsd_macos")["portable"] is False


def test_suggest_rewrites_returns_guidance() -> None:
    res = suggest_rewrites("find . -printf '%p\\n'\ncp --parents a/b dest/\n")
    assert res["suggestion_count"] == 2
    ids = {s["rule_id"] for s in res["suggestions"]}
    assert ids == {"find_printf", "cp_parents"}


def test_matrix_compat_score_differentiates_targets() -> None:
    res = matrix_compat_score("date -d 'tomorrow' +%F\n")
    assert res["matrix"]["gnu_linux"]["status"] == "pass"
    assert res["matrix"]["bsd_macos"]["status"] == "fail"
    assert res["matrix"]["alpine_busybox"]["status"] == "fail"


def test_lookup_flag_rule() -> None:
    sed = lookup_flag_rule("sed")
    assert sed["rule_count"] == 1
    assert sed["rules"][0]["rule_id"] == "sed_in_place"
    unknown = lookup_flag_rule("nonexistent_cmd")
    assert unknown["rule_count"] == 0


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("lookup_flag_rule", {"command": "grep"})
    assert res["rule_count"] == 1
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    with pytest.raises(ValueError):
        audit_portability("ls", target="plan9")
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
