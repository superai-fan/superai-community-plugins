"""Unit tests for win-path-sanitize."""

from __future__ import annotations

import json
import unicodedata
import pytest

from src.win_path_sanitize import (
    PLUGIN_ID,
    TOOL_SPEC,
    batch_sanitize_manifest,
    handle_tool_call,
    main,
    sanitize_filename,
    sanitize_path,
    validate_portability,
)

BS = chr(92)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-win-path-sanitize"
    assert {t["name"] for t in TOOL_SPEC} == {
        "sanitize_filename",
        "sanitize_path",
        "batch_sanitize_manifest",
        "validate_portability",
    }


def test_sanitize_filename_illegal_reserved_and_trailing() -> None:
    res = sanitize_filename("CON:bad*name?.txt ")
    assert "*" not in res["sanitized"]
    assert ":" not in res["sanitized"]
    assert "?" not in res["sanitized"]
    assert not res["sanitized"].endswith(" ")
    assert "illegal_chars_replaced" in res["actions"]

    res_r = sanitize_filename("CON.txt")
    assert res_r["sanitized"] == "_CON.txt"
    assert "reserved_name_prefixed" in res_r["actions"]


def test_sanitize_filename_nfc_and_utf8_truncation() -> None:
    nfd = unicodedata.normalize("NFD", "café.md")
    res_nfc = sanitize_filename(nfd)
    assert res_nfc["sanitized"] == unicodedata.normalize("NFC", "café.md")
    assert "nfc_normalized" in res_nfc["actions"]

    long_cjk = "报告" * 30 + ".pdf"
    res_trunc = sanitize_filename(long_cjk, max_bytes=32, preserve_extension=True)
    assert res_trunc["utf8_bytes"] <= 32
    assert res_trunc["sanitized"].endswith(".pdf")


def test_sanitize_path_strips_traversal_and_drive() -> None:
    raw = f"e:{BS}docs{BS}..{BS}bad:dir{BS}NUL.txt"
    res = sanitize_path(raw)
    assert BS not in res["sanitized"]
    assert ".." not in res["sanitized"]
    assert res["sanitized"] == "docs/bad_dir/_NUL.txt"
    assert "drive_prefix_stripped" in res["actions"]
    assert "traversal_segment_removed" in res["actions"]


def test_batch_sanitize_manifest_resolves_collisions() -> None:
    res = batch_sanitize_manifest(["Readme.md", "readme.md", "README.md", "CON.txt"])
    assert res["count"] == 4
    assert res["collision_resolutions"] == 2
    out_names = [m["sanitized"] for m in res["mappings"]]
    assert len({n.lower() for n in out_names}) == 4


def test_batch_sanitize_manifest_path_mode() -> None:
    res = batch_sanitize_manifest(["a/Note.md", "a/note.md"], mode="path")
    assert res["collision_resolutions"] == 1
    assert res["mappings"][1]["sanitized"] == "a/note_1.md"


def test_validate_portability_pass_and_fail() -> None:
    assert validate_portability("report_2026.pdf")["portable"] is True
    bad = validate_portability("COM1.txt.")
    assert bad["portable"] is False
    codes = {i["code"] for i in bad["issues"]}
    assert "WINDOWS_RESERVED_NAME" in codes
    assert "TRAILING_DOT_OR_SPACE" in codes


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("sanitize_filename", {"filename": "a*b.txt"})
    assert res["sanitized"] == "a_b.txt"
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    with pytest.raises(ValueError):
        sanitize_filename("x", max_bytes=2)
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
