"""Unit tests for cross-os-newline."""

from __future__ import annotations

import json
import pytest

from src.cross_os_newline import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_eol_samples,
    detect_binary_policy_mismatch,
    handle_tool_call,
    main,
    normalize_eol_content,
    summarize_repo_eol_health,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-cross-os-newline"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_eol_samples",
        "detect_binary_policy_mismatch",
        "normalize_eol_content",
        "summarize_repo_eol_health",
    }


def test_audit_eol_samples_clean() -> None:
    files = [
        {"path": "run.sh", "content": "#!/bin/sh\necho ok\n"},
        {"path": "win.bat", "content": "@echo off\r\necho ok\r\n"},
    ]
    res = audit_eol_samples(files)
    assert res["valid"] is True
    assert res["hygiene_score"] == 100


def test_audit_eol_samples_catches_all_issues() -> None:
    files = [
        {"path": "mixed.py", "content": "\ufeffa = 1\r\nb = 2\n"},
        {"path": "bad.sh", "content": "#!/bin/sh\r\necho hi"},
        {"path": "cr.txt", "content": "a\rb\n"},
        {"path": "nul.txt", "content": "a\x00b\n"},
        {"path": "win.bat", "content": "echo hi\n"},
    ]
    res = audit_eol_samples(files)
    assert res["valid"] is False
    codes = {f["code"] for f in res["findings"]}
    assert {
        "UTF8_BOM_PRESENT",
        "MIXED_LINE_ENDINGS",
        "UNEXPECTED_CRLF",
        "UNEXPECTED_LF",
        "BARE_CR_FOUND",
        "NUL_BYTE_IN_TEXT",
        "MISSING_FINAL_NEWLINE",
    } <= codes


def test_detect_binary_policy_mismatch() -> None:
    files = [
        {"path": "logo.png", "declared_kind": "text", "content": ""},
        {"path": "data.txt", "declared_kind": "text", "content": "abc\x00def"},
        {"path": "ok.py", "declared_kind": "text", "content": "x = 1\n"},
    ]
    res = detect_binary_policy_mismatch(files)
    assert res["clean"] is False
    assert res["mismatch_count"] == 2


def test_normalize_eol_content_lf_and_crlf() -> None:
    lf = normalize_eol_content("\ufeffline1\r\nline2", target_eol="lf")
    assert lf["bom_removed"] is True
    assert lf["normalized_content"] == "line1\nline2\n"

    crlf = normalize_eol_content("a\nb", target_eol="crlf")
    assert crlf["normalized_content"] == "a\r\nb\r\n"


def test_summarize_repo_eol_health() -> None:
    files = [
        {"path": "a.py", "content": "x = 1\n"},
        {"path": "b.py", "content": "y = 2\r\n"},
    ]
    res = summarize_repo_eol_health(files)
    assert res["by_extension"][".py"] == {"total": 2, "clean": 1, "flagged": 1}


def test_normalize_eol_invalid_target() -> None:
    with pytest.raises(ValueError):
        normalize_eol_content("abc", target_eol="cr")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("normalize_eol_content", {"content": "a\r\n"})
    assert res["normalized_content"] == "a\n"
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
