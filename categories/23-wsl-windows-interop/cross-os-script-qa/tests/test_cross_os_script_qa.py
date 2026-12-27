"""Unit tests for cross_os_script_qa."""

from __future__ import annotations

import json
import pytest

from src.cross_os_script_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_scripts_map,
    audit_single_script,
    explain_script_rules,
    handle_tool_call,
    main,
    suggest_portable_rewrites,
)

BS = chr(92)


def test_audit_single_script_clean() -> None:
    res = audit_single_script("test", "pytest -q")
    assert res["status"] == "pass"
    assert res["score"] == 100
    assert res["findings"] == []


def test_audit_single_script_flags_posix_patterns() -> None:
    res = audit_single_script(
        "build",
        "NODE_ENV=production node app.js && rm -rf dist && mkdir -p out && echo 'hi' | grep hi",
    )
    codes = {f["code"] for f in res["findings"]}
    assert res["status"] == "fail"
    assert "INLINE_ENV_PREFIX" in codes
    assert "POSIX_RM_RF" in codes
    assert "POSIX_MKDIR_P" in codes
    assert "SINGLE_QUOTE_TRAP" in codes
    assert "POSIX_PIPE_FILTER" in codes


def test_audit_single_script_flags_export_sh_tmp_and_bs() -> None:
    bs_cmd = f"python e:{BS}app{BS}run.py"
    r1 = audit_single_script("prep", "export FOO=$BAR && ./setup.sh /tmp/cache")
    c1 = {f["code"] for f in r1["findings"]}
    assert "EXPORT_BUILTIN" in c1
    assert "DOT_SLASH_SH" in c1
    assert "POSIX_VAR_SYNTAX" in c1
    assert "HARDCODED_TMP_PATH" in c1
    r2 = audit_single_script("win", bs_cmd)
    assert r2["status"] == "fail"
    assert r2["findings"][0]["code"] == "WIN_BACKSLASH_PATH"


def test_audit_scripts_map_aggregates() -> None:
    rep = audit_scripts_map(
        {
            "test": "pytest -q",
            "clean": "rm -rf build",
            "copy": "cp -r src dist",
        }
    )
    assert rep["script_count"] == 3
    assert rep["failed_count"] == 1
    assert rep["failed_scripts"] == ["clean"]
    assert rep["status"] == "fail"


def test_suggest_portable_rewrites_generates_python() -> None:
    out = suggest_portable_rewrites(
        {
            "clean": "rm -rf build dist",
            "prep": "mkdir -p out",
            "ok": "pytest -q",
        }
    )
    assert out["suggestion_count"] == 2
    by_name = {s["name"]: s for s in out["suggestions"]}
    assert "shutil.rmtree('build'" in by_name["clean"]["suggested"][0]
    assert "Path('out').mkdir" in by_name["prep"]["suggested"][0]


def test_explain_script_rules() -> None:
    one = explain_script_rules("INLINE_ENV_PREFIX")
    assert one["code"] == "INLINE_ENV_PREFIX"
    all_rules = explain_script_rules()
    assert all_rules["rule_count"] >= 10
    with pytest.raises(ValueError, match="Unknown rule code"):
        explain_script_rules("NOPE")


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        audit_scripts_map({})
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-cross-os-script-qa"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("audit_single_script", {"name": "lint", "command": "ruff check ."})
    assert out["status"] == "pass"
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
