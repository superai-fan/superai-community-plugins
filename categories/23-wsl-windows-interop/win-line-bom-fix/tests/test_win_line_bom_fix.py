"""Unit tests for win_line_bom_fix."""

from __future__ import annotations

import json
import pytest

from src.win_line_bom_fix import (
    PLUGIN_ID,
    TOOL_SPEC,
    batch_audit_buffers,
    handle_tool_call,
    inspect_text_hygiene,
    main,
    normalize_text_hygiene,
    recommend_eol_policy,
)


def test_inspect_text_hygiene_clean_lf() -> None:
    res = inspect_text_hygiene("line1\nline2\n", filename="app.py")
    assert res["status"] == "pass"
    assert res["score"] == 100
    assert res["dominant_eol"] == "lf"
    assert res["has_bom"] is False


def test_inspect_text_hygiene_flags_bom_shebang_and_mixed() -> None:
    text = "\ufeff#!/usr/bin/env bash\r\necho hi  \n"
    res = inspect_text_hygiene(text, filename="run.sh")
    codes = {f["code"] for f in res["findings"]}
    assert res["status"] == "fail"
    assert "BOM_WITH_SHEBANG" in codes
    assert "MIXED_LINE_ENDINGS" in codes
    assert "TRAILING_WHITESPACE" in codes


def test_inspect_text_hygiene_md_hard_break_allowed() -> None:
    res = inspect_text_hygiene("Line one  \nLine two\n", filename="README.md", allow_trailing_spaces_md=True)
    assert res["trailing_space_count"] == 0
    assert res["score"] == 100


def test_normalize_text_hygiene_to_lf() -> None:
    raw = "\ufeffalpha \t\r\nbeta\rgamma"
    out = normalize_text_hygiene(raw, target_eol="lf", strip_bom=True, trim_trailing=True, ensure_final_newline=True)
    assert out["changed"] is True
    assert out["bom_removed"] is True
    assert out["eols_converted"] == 2
    assert out["trailing_lines_trimmed"] == 1
    assert out["final_newline_added"] is True
    assert out["text"] == "alpha\nbeta\ngamma\n"


def test_normalize_text_hygiene_to_crlf_with_bom() -> None:
    out = normalize_text_hygiene("a\nb\n", target_eol="crlf", strip_bom=False, add_bom=True)
    assert out["bom_added"] is True
    assert out["text"] == "\ufeffa\r\nb\r\n"


def test_recommend_eol_policy_variants() -> None:
    ps_pol = recommend_eol_policy("deploy.ps1")
    sh_pol = recommend_eol_policy("build.sh")
    mk_pol = recommend_eol_policy("Makefile")
    assert ps_pol["recommended_eol"] == "crlf" and ps_pol["recommended_bom"] is True
    assert sh_pol["recommended_eol"] == "lf" and sh_pol["recommended_bom"] is False
    assert mk_pol["recommended_eol"] == "lf"


def test_batch_audit_buffers_and_errors() -> None:
    rep = batch_audit_buffers({"ok.py": "x = 1\n", "bad.sh": "#!/bin/sh\r\necho 1\r\n"})
    assert rep["file_count"] == 2
    assert rep["status"] == "fail"
    assert rep["failed_files"] == ["bad.sh"]
    with pytest.raises(ValueError, match="target_eol must be one of"):
        normalize_text_hygiene("a", target_eol="cr")
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-win-line-bom-fix"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("recommend_eol_policy", {"filename": "tool.bat"})
    assert out["recommended_eol"] == "crlf"
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
