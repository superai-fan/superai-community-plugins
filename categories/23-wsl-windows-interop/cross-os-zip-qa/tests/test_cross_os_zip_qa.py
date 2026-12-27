"""Unit tests for cross_os_zip_qa."""

from __future__ import annotations

import json
import pytest

from src.cross_os_zip_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_archive_permissions,
    audit_release_archive,
    check_root_wrapping,
    handle_tool_call,
    main,
    suggest_archive_cleanup,
)

BS = chr(92)


def test_audit_release_archive_clean_bundle() -> None:
    res = audit_release_archive(
        entries=[
            {"path": "app-1.0/", "mode": "0755", "type": "dir"},
            {"path": "app-1.0/bin/cli.sh", "mode": "0755", "type": "file"},
            {"path": "app-1.0/README.md", "mode": "0644", "type": "file"},
        ],
        expected_root="app-1.0",
    )
    assert res["status"] == "pass"
    assert res["score"] == 100
    assert res["wrapping"]["matches_expected"] is True


def test_audit_release_archive_flags_traversal_reserved_and_collision() -> None:
    bs_path = f"app-1.0{BS}bin{BS}run"
    res = audit_release_archive(
        entries=[
            {"path": "../escape.txt", "mode": "0644"},
            {"path": "app-1.0/CON.txt", "mode": "0644"},
            {"path": "app-1.0/Readme.md", "mode": "0644"},
            {"path": "app-1.0/readme.md", "mode": "0644"},
            {"path": bs_path, "mode": "0755"},
            {"path": "app-1.0/.DS_Store", "mode": "0644"},
            {"path": "app-1.0/link", "mode": "0777", "type": "symlink"},
        ],
    )
    codes = {f["code"] for f in res["findings"]}
    assert res["status"] == "fail"
    assert "PATH_TRAVERSAL" in codes
    assert "WIN_RESERVED_NAME" in codes
    assert "CASE_COLLISION" in codes
    assert "BACKSLASH_SEPARATOR" in codes
    assert "OS_JUNK_ENTRY" in codes
    assert "SYMLINK_IN_ARCHIVE" in codes


def test_check_root_wrapping_variants() -> None:
    wrapped = check_root_wrapping(["pkg/a.py", "pkg/sub/b.py"], expected_root="pkg")
    flat = check_root_wrapping(["README.md", "pkg/a.py"])
    assert wrapped["wrapped"] is True
    assert wrapped["detected_root"] == "pkg"
    assert flat["wrapped"] is False
    assert flat["root_files"] == ["README.md"]


def test_audit_archive_permissions_detects_mode_bugs() -> None:
    res = audit_archive_permissions(
        entries=[
            {"path": "pkg/bin/tool", "mode": "0644"},
            {"path": "pkg/data.json", "mode": "0777"},
            {"path": "pkg/secret.txt", "mode": "0000"},
            {"path": "pkg/sub/", "mode": "0644", "type": "dir"},
        ]
    )
    codes = {f["code"] for f in res["findings"]}
    assert res["status"] == "fail"
    assert "MISSING_EXEC_BIT" in codes
    assert "WORLD_WRITABLE_0777" in codes
    assert "OWNER_NOT_READABLE" in codes
    assert "DIR_NOT_TRAVERSABLE" in codes


def test_audit_archive_permissions_exec_paths_and_doc_exec() -> None:
    res = audit_archive_permissions(
        entries=[
            {"path": "pkg/runner", "mode": "0644"},
            {"path": "pkg/notes.md", "mode": "0755"},
        ],
        exec_paths=["pkg/runner"],
    )
    codes = {f["code"] for f in res["findings"]}
    assert "MISSING_EXEC_BIT" in codes
    assert "UNEXPECTED_EXEC_BIT" in codes


def test_suggest_archive_cleanup_drops_junk_and_wraps_root() -> None:
    plan = suggest_archive_cleanup(
        entries=[
            {"path": "README.md", "mode": "0777"},
            {"path": "bin/start.sh", "mode": "0644"},
            {"path": ".DS_Store", "mode": "0644"},
            {"path": "__MACOSX/._README.md", "mode": "0644"},
            {"path": "../bad", "mode": "0644"},
        ],
        root_name="release-1.0",
    )
    assert plan["kept_count"] == 2
    assert plan["dropped_count"] == 3
    by_path = {e["path"]: e for e in plan["entries"]}
    assert by_path["release-1.0/README.md"]["recommended_mode"] == "0644"
    assert by_path["release-1.0/bin/start.sh"]["recommended_mode"] == "0755"


def test_invalid_mode_and_error_handling() -> None:
    with pytest.raises(ValueError, match="invalid octal mode"):
        audit_archive_permissions([{"path": "a", "mode": "0999"}])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("invalid_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-cross-os-zip-qa"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("check_root_wrapping", {"paths": ["v1/a.txt"]})
    assert out["wrapped"] is True
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
