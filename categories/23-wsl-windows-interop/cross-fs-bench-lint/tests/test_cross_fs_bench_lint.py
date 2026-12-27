"""Unit tests for cross-fs-bench-lint."""

from __future__ import annotations

import json
import pytest

from src.cross_fs_bench_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_paths,
    audit_symlinks,
    handle_tool_call,
    main,
    score_io_hotspots,
    suggest_rename_fixes,
)

BS = chr(92)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-cross-fs-bench-lint"
    assert {tool["name"] for tool in TOOL_SPEC} == {
        "audit_paths",
        "score_io_hotspots",
        "audit_symlinks",
        "suggest_rename_fixes",
    }


def test_audit_paths_detects_mnt_hotspots_and_case_collision() -> None:
    paths = [
        "/mnt/e/workspace/app/node_modules/pkg/index.js",
        "/mnt/e/workspace/app/.git/index",
        "/srv/projects/app/Readme.md",
        "/srv/projects/app/readme.md",
    ]
    result = audit_paths(paths)
    assert result["mnt_hotspot_count"] == 2
    assert result["case_collision_count"] == 1
    codes = {f["code"] for f in result["findings"]}
    assert "MNT_IO_HOTSPOT" in codes
    assert "CASE_COLLISION" in codes


def test_audit_paths_detects_reserved_names_illegal_chars_and_trailing() -> None:
    paths = [
        "/srv/projects/app/CON.txt",
        "/srv/projects/app/LPT9",
        "/srv/projects/app/nul.log",
        "/srv/projects/app/bad*name?.txt",
        "/srv/projects/app/trailing.",
        "/srv/projects/app/space ",
    ]
    result = audit_paths(paths)
    assert result["reserved_name_count"] == 3
    codes = {f["code"] for f in result["findings"]}
    assert "WINDOWS_RESERVED_NAME" in codes
    assert "ILLEGAL_WINDOWS_CHAR" in codes
    assert "TRAILING_DOT_OR_SPACE" in codes


def test_audit_paths_max_path_and_prefix() -> None:
    deep = "/srv/projects/" + "/".join(["segment"] * 30) + "/file.txt"
    result = audit_paths([deep], max_path=260, warn_path=240, base_prefix_len=20)
    assert result["max_path_violation_count"] == 1
    codes = {f["code"] for f in result["findings"]}
    assert "MAX_PATH_EXCEEDED" in codes


def test_audit_paths_handles_dynamic_windows_backslashes() -> None:
    win_path = f"e:{BS}workspace{BS}app{BS}target{BS}debug.bin"
    result = audit_paths([win_path])
    assert result["mnt_hotspot_count"] == 1


def test_score_io_hotspots_classifies_tiers_and_priority() -> None:
    hot = score_io_hotspots(
        [
            "/mnt/e/workspace/app/node_modules/a.js",
            "/mnt/e/workspace/app/data.sqlite3",
            "/srv/projects/app/main.py",
        ],
        workload="watch",
    )
    assert hot["migration_priority"] == "high"
    assert hot["hot_paths_on_cross_fs"] == 2
    assert hot["tier_counts"]["wsl_mnt_drvfs"] == 2
    assert hot["tier_counts"]["native_ext4"] == 1

    clean = score_io_hotspots(["/srv/projects/app/main.py"], workload="git")
    assert clean["migration_priority"] == "low"


def test_audit_symlinks_boundary_escape_absolute_and_broken() -> None:
    links = [
        {"path": "/srv/projects/app/mnt_link", "target": "/mnt/e/shared/data"},
        {"path": "/srv/projects/app/abs_link", "target": "/opt/tools/bin"},
        {"path": "/srv/projects/app/escape_link", "target": "../../../etc/hosts"},
        {"path": "/srv/projects/app/self_link", "target": "/srv/projects/app/self_link"},
    ]
    result = audit_symlinks(
        links,
        workspace_root="/srv/projects/app",
        existing_paths=["/opt/tools/bin"],
    )
    codes = {f["code"] for f in result["findings"]}
    assert "CROSS_BOUNDARY_SYMLINK" in codes
    assert "ABSOLUTE_POSIX_SYMLINK" in codes
    assert "SYMLINK_ESCAPES_ROOT" in codes
    assert "SYMLINK_SELF_LOOP" in codes
    assert "BROKEN_SYMLINK_TARGET" in codes


def test_audit_symlinks_detects_multihop_cycle() -> None:
    links = [
        {"path": "/srv/projects/app/a", "target": "/srv/projects/app/b"},
        {"path": "/srv/projects/app/b", "target": "/srv/projects/app/a"},
    ]
    result = audit_symlinks(links, workspace_root="/srv/projects/app")
    assert result["cycle_count"] == 1
    assert any(f["code"] == "SYMLINK_CYCLE" for f in result["findings"])


def test_suggest_rename_fixes_resolves_conflicts() -> None:
    paths = [
        "/srv/projects/app/CON.txt",
        "/srv/projects/app/bad:name*.md",
        "/srv/projects/app/trailing.",
        "/srv/projects/app/App.md",
        "/srv/projects/app/app.md",
    ]
    result = suggest_rename_fixes(paths)
    assert result["rename_count"] == 4
    by_orig = {item["original_name"]: item for item in result["suggestions"]}
    assert by_orig["CON.txt"]["suggested_name"] == "_CON.txt"
    assert "*" not in by_orig["bad:name*.md"]["suggested_name"]
    assert not by_orig["trailing."]["suggested_name"].endswith(".")
    assert by_orig["app.md"]["suggested_name"] == "app_1.md"


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("score_io_hotspots", {"paths": ["/srv/projects/ok.py"]})
    assert res["migration_priority"] == "low"
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})
    with pytest.raises(ValueError):
        score_io_hotspots([], workload="invalid")
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
