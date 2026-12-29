"""Unit tests for wsl-path-alias."""

from __future__ import annotations

import json
import pytest

from src.wsl_path_alias import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_bookmarks,
    convert_path_pair,
    export_posix_bookmarks,
    handle_tool_call,
    main,
    resolve_bookmark,
)

BS = chr(92)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-wsl-path-alias"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_bookmarks",
        "resolve_bookmark",
        "convert_path_pair",
        "export_posix_bookmarks",
    }


def test_convert_path_pair_both_directions() -> None:
    w = convert_path_pair(f"e:{BS}workspace{BS}app")
    assert w["host_path"] == "e:/workspace/app"
    assert w["wsl_path"] == "/mnt/e/workspace/app"

    m = convert_path_pair("/mnt/d/tools/bin")
    assert m["host_path"] == "d:/tools/bin"
    assert m["wsl_path"] == "/mnt/d/tools/bin"

    p = convert_path_pair("/srv/projects/api")
    assert p["convertible"] is False


def test_audit_bookmarks_clean() -> None:
    res = audit_bookmarks([
        {"alias": "api", "wsl_path": "/srv/projects/api"},
        {"alias": "web", "wsl_path": "/srv/projects/web"},
    ])
    assert res["valid"] is True
    assert res["hygiene_score"] == 100


def test_audit_bookmarks_catches_issues() -> None:
    res = audit_bookmarks([
        {"alias": "cd", "wsl_path": "/srv/a"},
        {"alias": "bad name", "wsl_path": ""},
        {"alias": "api", "host_path": "e:/workspace/app"},
        {"alias": "api", "wsl_path": "/mnt/e/workspace/app"},
        {"alias": "sub", "wsl_path": "/mnt/e/workspace/app/sub"},
    ])
    assert res["valid"] is False
    codes = {f["code"] for f in res["findings"]}
    assert {
        "RESERVED_ALIAS_NAME",
        "INVALID_ALIAS_NAME",
        "EMPTY_BOOKMARK_PATH",
        "DUPLICATE_ALIAS",
        "DUPLICATE_TARGET_PATH",
        "NESTED_BOOKMARK_ROOT",
        "MNT_PROJECT_ROOT",
    } <= codes


def test_resolve_bookmark_found_missing_and_traversal() -> None:
    bms = [{"alias": "api", "host_path": "e:/workspace/api"}]
    ok = resolve_bookmark(bms, "api", subpath="src/main.py")
    assert ok["found"] is True
    assert ok["host_path"] == "e:/workspace/api/src/main.py"
    assert ok["wsl_path"] == "/mnt/e/workspace/api/src/main.py"

    assert resolve_bookmark(bms, "nope")["found"] is False
    with pytest.raises(ValueError):
        resolve_bookmark(bms, "api", subpath="../secret")


def test_export_posix_bookmarks() -> None:
    res = export_posix_bookmarks(
        [{"alias": "my-api", "wsl_path": "/srv/projects/api"}],
        var_prefix="DEV_",
        include_jump_funcs=True,
    )
    assert res["exported_count"] == 1
    assert "export DEV_MY_API='/srv/projects/api'" in res["script"]
    assert "go_my_api() { cd '/srv/projects/api'; }" in res["script"]


def test_convert_path_pair_empty_raises() -> None:
    with pytest.raises(ValueError):
        convert_path_pair("")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("convert_path_pair", {"path": "e:/repo"})
    assert res["wsl_path"] == "/mnt/e/repo"
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
