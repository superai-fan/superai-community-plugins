"""Unit tests for win-path-case-qa."""

from __future__ import annotations

import json
import pytest

from src.win_path_case_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_repo_paths,
    check_checkout_limits,
    find_case_collisions,
    handle_tool_call,
    main,
    suggest_git_renames,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-win-path-case-qa"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_repo_paths",
        "find_case_collisions",
        "suggest_git_renames",
        "check_checkout_limits",
    }


def test_audit_repo_paths_clean() -> None:
    res = audit_repo_paths(["src/main.py", "src/utils.py", "docs/guide.md"])
    assert res["valid"] is True
    assert res["compatibility_score"] == 100


def test_audit_repo_paths_catches_all_hazards() -> None:
    paths = [
        "src/App.py",
        "src/app.py",
        "Docs/a.md",
        "docs/b.md",
        "docs/CON.txt",
        "bad*dir/file.",
        "item",
        "item/child.txt",
    ]
    res = audit_repo_paths(paths)
    assert res["valid"] is False
    codes = {f["code"] for f in res["findings"]}
    assert {
        "FILE_CASE_COLLISION",
        "DIR_CASE_COLLISION",
        "WINDOWS_RESERVED_NAME",
        "ILLEGAL_WINDOWS_CHAR",
        "TRAILING_DOT_OR_SPACE",
        "FILE_DIR_CLASH",
    } <= codes


def test_find_case_collisions() -> None:
    res = find_case_collisions(["Src/a.py", "src/b.py", "README.md", "readme.md"])
    assert res["clean"] is False
    assert res["file_collision_count"] == 1
    assert res["dir_collision_count"] == 1


def test_suggest_git_renames() -> None:
    res = suggest_git_renames(["src/App.py", "src/app.py", "docs/NUL.md", "bad:file."])
    assert res["rename_count"] == 3
    by_src = {r["source"]: r for r in res["renames"]}
    assert by_src["src/app.py"]["target"] == "src/app_1.py"
    assert by_src["docs/NUL.md"]["target"] == "docs/_NUL.md"
    assert by_src["bad:file."]["target"] == "bad_file"


def test_check_checkout_limits() -> None:
    deep = "a/" * 130 + "file.py"
    res = check_checkout_limits([deep, "short.py"], prefix_len=20, max_path=260)
    assert res["safe"] is False
    assert res["violation_count"] == 1


def test_check_checkout_limits_invalid() -> None:
    with pytest.raises(ValueError):
        check_checkout_limits([], prefix_len=-1)


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("find_case_collisions", {"paths": ["a.py", "b.py"]})
    assert res["clean"] is True
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
