"""Unit tests for crlf-gitattr-gen."""

from __future__ import annotations

import json
import pytest

from src.crlf_gitattr_gen import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_editorconfig,
    audit_gitattributes,
    generate_editorconfig,
    generate_gitattributes,
    handle_tool_call,
    main,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-crlf-gitattr-gen"
    assert {t["name"] for t in TOOL_SPEC} == {
        "generate_gitattributes",
        "generate_editorconfig",
        "audit_gitattributes",
        "audit_editorconfig",
    }


def test_generate_gitattributes_and_audit_clean() -> None:
    gen = generate_gitattributes(
        stacks=["python", "shell", "windows_scripts"],
        extra_lf=["*.proto"],
        extra_crlf=["*.reg"],
    )
    assert "*.py text eol=lf" in gen["content"]
    assert "*.sh text eol=lf" in gen["content"]
    assert "*.bat text eol=crlf" in gen["content"]
    assert "*.proto text eol=lf" in gen["content"]
    assert "*.reg text eol=crlf" in gen["content"]
    assert "*.png binary" in gen["content"]

    audited = audit_gitattributes(gen["content"])
    assert audited["valid"] is True
    assert audited["hygiene_score"] == 100


def test_audit_gitattributes_catches_conflicts_and_crlf() -> None:
    raw = (
        "*.sh text eol=crlf\r\n"
        "*.py text eol=lf\r\n"
        "*.py text eol=crlf\r\n"
        "*.txt text eol=weird\r\n"
    )
    res = audit_gitattributes(raw)
    assert res["valid"] is False
    codes = {f["code"] for f in res["findings"]}
    assert {
        "CRLF_LINE_ENDINGS",
        "SHELL_SCRIPT_CRLF",
        "CONFLICTING_EOL_RULE",
        "INVALID_EOL_VALUE",
        "MISSING_DEFAULT_TEXT_RULE",
    } <= codes


def test_generate_editorconfig_and_audit_clean() -> None:
    res = generate_editorconfig(stacks=["python", "go", "docs", "windows_scripts"], default_indent_size=2)
    assert res["audit"]["valid"] is True
    assert res["audit"]["hygiene_score"] == 100
    assert "root = true" in res["content"]
    assert "[*.{py,pyi}]" in res["content"]
    assert "[*.{bat,cmd,ps1}]" in res["content"]


def test_audit_editorconfig_catches_errors() -> None:
    raw = (
        "[*]\r\n"
        "end_of_line = mac\r\n"
        "indent_style = dots\r\n"
        "charset = ascii\r\n"
        "indent_size = 0\r\n"
        "badline\r\n"
    )
    res = audit_editorconfig(raw)
    assert res["valid"] is False
    codes = {f["code"] for f in res["findings"]}
    assert {
        "CRLF_LINE_ENDINGS",
        "MISSING_ROOT_TRUE",
        "INVALID_END_OF_LINE",
        "INVALID_INDENT_STYLE",
        "INVALID_CHARSET",
        "INVALID_INDENT_SIZE",
        "MALFORMED_LINE",
    } <= codes


def test_generate_editorconfig_validation() -> None:
    with pytest.raises(ValueError):
        generate_editorconfig(charset="utf-32")
    with pytest.raises(ValueError):
        generate_editorconfig(default_indent_size=12)


def test_audit_gitattributes_duplicate_same_eol() -> None:
    res = audit_gitattributes("* text=auto eol=lf\n*.sh text eol=lf\n*.sh text eol=lf\n")
    assert res["valid"] is True
    assert any(f["code"] == "DUPLICATE_PATTERN" for f in res["findings"])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("generate_gitattributes", {"stacks": ["python"]})
    assert "*.py text eol=lf" in res["content"]
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
