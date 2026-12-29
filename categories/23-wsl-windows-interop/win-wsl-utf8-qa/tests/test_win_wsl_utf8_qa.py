"""Unit tests for win_wsl_utf8_qa."""

from __future__ import annotations

import json
import pytest

from src.win_wsl_utf8_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_encoding_manifest,
    audit_locale_env,
    handle_tool_call,
    inspect_byte_sample,
    main,
    recommend_utf8_env,
)


def test_audit_locale_env_wsl_clean_and_bad() -> None:
    ok = audit_locale_env({"LANG": "C.UTF-8", "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}, runtime_os="wsl")
    assert ok["status"] == "pass"
    assert ok["score"] == 100

    bad = audit_locale_env({"LANG": "C", "PYTHONUTF8": "0", "PYTHONIOENCODING": "latin-1"}, runtime_os="wsl")
    codes = {f["code"] for f in bad["findings"]}
    assert bad["status"] == "fail"
    assert "NON_UTF8_LOCALE" in codes
    assert "PYTHONUTF8_DISABLED" in codes
    assert "NON_UTF8_PYTHONIOENCODING" in codes


def test_audit_locale_env_windows_recommends_pythonutf8() -> None:
    res = audit_locale_env({}, runtime_os="windows")
    assert res["status"] == "pass"
    assert res["findings"][0]["code"] == "PYTHONUTF8_NOT_ENABLED"


def test_inspect_byte_sample_utf8_and_bom() -> None:
    bom_sample = inspect_byte_sample("ef bb bf 68 65 6c 6c 6f", filename="run.sh")
    assert bom_sample["bom"] == "utf-8-bom"
    assert bom_sample["valid_utf8"] is True
    assert bom_sample["findings"][0]["code"] == "UTF8_BOM_ON_CROSS_OS_FILE"

    invalid = inspect_byte_sample("ff fe 61 00")
    assert invalid["bom"] == "utf-16-le"
    assert invalid["status"] == "fail"
    assert "WIDE_UNICODE_BOM" in {f["code"] for f in invalid["findings"]}


def test_inspect_byte_sample_rejects_bad_hex() -> None:
    with pytest.raises(ValueError, match="even number"):
        inspect_byte_sample("abc")
    with pytest.raises(ValueError, match="invalid hexadecimal"):
        inspect_byte_sample("zzzz")


def test_audit_encoding_manifest() -> None:
    rep = audit_encoding_manifest(
        {
            "app.py": {"encoding": "utf-8", "hex_bytes": "70 72 69 6e 74 28 29"},
            "legacy.txt": {"encoding": "cp1252"},
            "wide.cfg": {"encoding": "utf-16-le"},
            "run.sh": {"encoding": "utf-8-sig"},
        }
    )
    codes = {f["code"] for f in rep["findings"]}
    assert rep["status"] == "fail"
    assert "LEGACY_ENCODING" in codes
    assert "WIDE_ENCODING_DECLARED" in codes
    assert "UTF8_BOM_DECLARED" in codes


def test_recommend_utf8_env() -> None:
    wsl = recommend_utf8_env("wsl")
    win = recommend_utf8_env("windows")
    assert wsl["vars"]["LANG"] == "C.UTF-8"
    assert win["vars"]["PYTHONUTF8"] == "1"


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="runtime_os must be one of"):
        recommend_utf8_env("beos")
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-win-wsl-utf8-qa"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("inspect_byte_sample", {"hex_bytes": "6f 6b"})
    assert out["valid_utf8"] is True
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
