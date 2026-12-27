"""Unit tests for env-path-bridge."""

from __future__ import annotations

import json
import pytest

from src.env_path_bridge import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_path,
    detect_shadowed_binaries,
    generate_normalized_exports,
    handle_tool_call,
    main,
    parse_wslenv,
)

BS = chr(92)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-env-path-bridge"
    names = {tool["name"] for tool in TOOL_SPEC}
    assert names == {
        "audit_path",
        "parse_wslenv",
        "detect_shadowed_binaries",
        "generate_normalized_exports",
    }


def test_audit_posix_path_detects_duplicates_empty_relative_and_mnt() -> None:
    raw = "/usr/local/bin::./local:/mnt/e/tools/node:/usr/local/bin/"
    result = audit_path(raw, os_style="posix")
    codes = {item["code"] for item in result["findings"]}
    assert "EMPTY_ENTRY" in codes
    assert "RELATIVE_ENTRY" in codes
    assert "MNT_INTEROP_ENTRY" in codes
    assert "DUPLICATE_ENTRY" in codes
    assert "TRAILING_SLASH" in codes
    assert result["clean_path"] == "/usr/local/bin:./local:/mnt/e/tools/node"
    assert result["hygiene_score"] < 100


def test_audit_windows_path_with_dynamic_backslashes() -> None:
    entry1 = f"e:{BS}tools{BS}node"
    entry2 = f"E:{BS}tools{BS}node{BS}"
    entry3 = f" {chr(34)}e:{BS}sdk{BS}python{chr(34)}"
    raw = ";".join([entry1, entry2, entry3])
    result = audit_path(raw, os_style="auto")
    assert result["os_style"] == "windows"
    codes = {item["code"] for item in result["findings"]}
    assert "DUPLICATE_ENTRY" in codes
    assert "QUOTED_ENTRY" in codes
    assert "SURROUNDING_WHITESPACE" in codes
    assert result["unique_entries"] == 2


def test_audit_path_length_thresholds() -> None:
    long_parts = [f"/opt/pkg_{i:03d}/" + ("a" * 80) for i in range(55)]
    result = audit_path(":".join(long_parts), os_style="posix")
    codes = {item["code"] for item in result["findings"]}
    assert "PATH_LENGTH_WARNING" in codes


def test_audit_clean_posix_path_perfect_score() -> None:
    result = audit_path("/usr/local/bin:/usr/bin:/bin", os_style="posix")
    assert result["hygiene_score"] == 100
    assert result["findings"] == []


def test_parse_wslenv_valid_flags() -> None:
    result = parse_wslenv("PROJECT_ROOT/p:TOOL_DIRS/l/w:SHARED_MODE/u")
    assert result["valid"] is True
    assert result["entry_count"] == 3
    assert result["entries"][0]["translation"] == "single_path"
    assert result["entries"][1]["direction"] == "wsl_to_win"
    assert result["entries"][2]["direction"] == "win_to_wsl"
    assert result["normalized_wslenv"] == "PROJECT_ROOT/p:TOOL_DIRS/l/w:SHARED_MODE/u"


def test_parse_wslenv_detects_conflicts_and_invalid_flags() -> None:
    raw = "BAD_BOTH/p/l:DIR_CONFLICT/u/w:UNKNOWN/z:PATH/u:DUP/p:DUP/p::123INVALID/p"
    result = parse_wslenv(raw)
    assert result["valid"] is False
    codes = {item["code"] for item in result["findings"]}
    assert "CONFLICTING_PATH_FLAGS" in codes
    assert "CONFLICTING_DIRECTION_FLAGS" in codes
    assert "INVALID_FLAG" in codes
    assert "SENSITIVE_VARIABLE" in codes
    assert "DUPLICATE_VARIABLE" in codes
    assert "EMPTY_WSLENV_TOKEN" in codes
    assert "INVALID_VAR_NAME" in codes


def test_detect_shadowed_binaries_cross_os() -> None:
    path_val = "/usr/local/bin:/mnt/e/tools/bin:/usr/bin"
    inventory = {
        "/usr/local/bin": ["python3"],
        "/mnt/e/tools/bin": ["node", "python3"],
        "/usr/bin": ["node", "grep"],
    }
    result = detect_shadowed_binaries(path_val, inventory)
    assert result["shadowed_count"] == 2
    assert result["cross_os_shadow_count"] == 2
    by_name = {item["binary"]: item for item in result["shadowed"]}
    assert by_name["node"]["winner"]["directory"] == "/mnt/e/tools/bin"
    assert by_name["python3"]["winner"]["directory"] == "/usr/local/bin"


def test_detect_shadowed_binaries_case_insensitive_windows() -> None:
    d1 = f"e:{BS}tools{BS}a"
    d2 = f"e:{BS}tools{BS}b"
    result = detect_shadowed_binaries(
        f"{d1};{d2}",
        {d1: ["Node.exe"], d2: ["node.exe"]},
        os_style="windows",
    )
    assert result["case_insensitive"] is True
    assert result["shadowed_count"] == 1


def test_generate_normalized_exports_filters_and_converts() -> None:
    win_entry = f"e:{BS}workspace{BS}bin"
    result = generate_normalized_exports(
        posix_path="/usr/local/bin:/mnt/e/old/bin:./rel:/usr/local/bin",
        windows_path=f"{win_entry};{win_entry}",
        wslenv_value="PROJECT_ROOT/p:PROJECT_ROOT/p",
        drop_mnt_interop=True,
        convert_windows_to_mnt=False,
        target_format="posix_sh",
    )
    assert result["posix_path"] == "/usr/local/bin"
    assert result["wslenv"] == "PROJECT_ROOT/p"
    assert "export PATH='/usr/local/bin'" in result["rendered"]
    assert "export WSLENV='PROJECT_ROOT/p'" in result["rendered"]
    reasons = {item["reason"] for item in result["dropped_entries"]}
    assert {"mnt_interop_dropped", "relative_entry", "duplicate", "duplicate_windows"} <= reasons


def test_generate_normalized_exports_convert_to_mnt_and_json() -> None:
    result = generate_normalized_exports(
        posix_path="/usr/bin",
        windows_path=f"e:{BS}tools{BS}cli",
        wslenv_value="APP_ROOT/p",
        convert_windows_to_mnt=True,
        target_format="json",
        use_backslashes_for_windows=True,
    )
    parsed = json.loads(result["rendered"])
    assert "/mnt/e/tools/cli" in parsed["posix_path"]
    assert parsed["windows_path"] == [f"e:{BS}tools{BS}cli"]


def test_handle_tool_call_and_cli_errors(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("parse_wslenv", {"wslenv_value": "MY_DIR/p"})
    assert res["valid"] is True
    with pytest.raises(ValueError):
        handle_tool_call("nonexistent_tool", {})
    with pytest.raises(ValueError):
        generate_normalized_exports(target_format="invalid")
    exit_code = main(["--list-tools"])
    assert exit_code == 0
    captured = json.loads(capsys.readouterr().out)
    assert captured["plugin_id"] == PLUGIN_ID
