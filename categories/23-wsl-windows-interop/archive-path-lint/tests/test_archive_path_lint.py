"""Unit tests for archive-path-lint."""

from __future__ import annotations

import json
import unicodedata
import pytest

from src.archive_path_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_archive_entries,
    audit_filename_encodings,
    check_compression_ratios,
    handle_tool_call,
    main,
    plan_safe_extraction,
)

BS = chr(92)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-archive-path-lint"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_archive_entries",
        "check_compression_ratios",
        "audit_filename_encodings",
        "plan_safe_extraction",
    }


def test_audit_archive_entries_clean() -> None:
    res = audit_archive_entries(["src/main.py", "docs/readme.md", "assets/logo.png"])
    assert res["safe"] is True
    assert res["safety_score"] == 100


def test_audit_archive_entries_detects_all_hazards() -> None:
    entries = [
        {"name": "../zipslip.sh"},
        {"name": "/opt/app/abs_demo"},
        {"name": f"dir{BS}file.txt"},
        {"name": "app/CON.txt"},
        {"name": "app/bad*name.txt"},
        {"name": "app/Readme.md"},
        {"name": "app/readme.md"},
        {"name": "link", "is_symlink": True, "link_target": "../../outside"},
    ]
    res = audit_archive_entries(entries)
    assert res["safe"] is False
    codes = {f["code"] for f in res["findings"]}
    assert {
        "PATH_TRAVERSAL",
        "ABSOLUTE_ENTRY_PATH",
        "BACKSLASH_SEPARATOR",
        "WINDOWS_RESERVED_NAME",
        "ILLEGAL_WINDOWS_CHAR",
        "CASE_COLLISION",
        "UNSAFE_SYMLINK_TARGET",
    } <= codes


def test_check_compression_ratios_flags_zip_bomb() -> None:
    res = check_compression_ratios(
        [{"name": "bomb.bin", "compressed_bytes": 1000, "uncompressed_bytes": 250000}],
        max_entry_ratio=100.0,
    )
    assert res["safe"] is False
    assert any(f["code"] == "HIGH_COMPRESSION_RATIO" for f in res["findings"])

    ok = check_compression_ratios(
        [{"name": "notes.txt", "compressed_bytes": 1000, "uncompressed_bytes": 2500}],
    )
    assert ok["safe"] is True


def test_audit_filename_encodings() -> None:
    nfd_name = unicodedata.normalize("NFD", "docs/café.txt")
    res = audit_filename_encodings([
        {"name": "docs/报告.md", "utf8_flag": False},
        {"name": nfd_name, "utf8_flag": True},
        {"name": "bad\ufffdname.txt", "utf8_flag": True},
        {"name": "ctrl\x07.txt", "utf8_flag": True},
    ])
    assert res["clean"] is False
    codes = {f["code"] for f in res["findings"]}
    assert {
        "NON_ASCII_WITHOUT_UTF8_FLAG",
        "NON_NFC_NORMALIZATION",
        "REPLACEMENT_CHAR_FOUND",
        "CONTROL_CHAR_IN_NAME",
    } <= codes


def test_plan_safe_extraction_filters_and_dedups() -> None:
    entries = [
        {"name": "../escape.sh"},
        {"name": "e:/abs/file.txt"},
        {"name": "app/CON.txt"},
        {"name": "app/Note.md"},
        {"name": "app/note.md"},
    ]
    res = plan_safe_extraction(entries, target_root="out")
    assert res["accepted_count"] == 3
    assert res["rejected_count"] == 2
    dests = [item["destination"] for item in res["accepted"]]
    assert "out/app/_CON.txt" in dests
    assert "out/app/note_1.md" in dests


def test_audit_archive_entries_max_path() -> None:
    deep = "a/" * 140 + "leaf.txt"
    res = audit_archive_entries([deep], max_path_len=260)
    assert res["safe"] is False
    assert any(f["code"] == "MAX_PATH_EXCEEDED" for f in res["findings"])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("check_compression_ratios", {"entries": []})
    assert res["safe"] is True
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
