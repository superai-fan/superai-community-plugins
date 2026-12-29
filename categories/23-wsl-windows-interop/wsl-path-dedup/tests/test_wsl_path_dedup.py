"""Unit tests for wsl-path-dedup."""

from __future__ import annotations

import json
import pytest

from src.wsl_path_dedup import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_retention_plan,
    find_duplicate_groups,
    handle_tool_call,
    identify_hardlink_candidates,
    main,
    summarize_bloat_by_dir,
)

SHA_A = "a" * 64
SHA_B = "b" * 64


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-wsl-path-dedup"
    assert {t["name"] for t in TOOL_SPEC} == {
        "find_duplicate_groups",
        "identify_hardlink_candidates",
        "build_retention_plan",
        "summarize_bloat_by_dir",
    }


def test_find_duplicate_groups_and_wasted_bytes() -> None:
    files = [
        {"path": "/srv/a/f1.bin", "size_bytes": 1000, "sha256": SHA_A},
        {"path": "/mnt/e/a/f1.bin", "size_bytes": 1000, "sha256": SHA_A},
        {"path": "/srv/b/f2.bin", "size_bytes": 500, "sha256": SHA_B},
    ]
    res = find_duplicate_groups(files)
    assert res["duplicate_group_count"] == 1
    assert res["cross_fs_group_count"] == 1
    assert res["total_wasted_bytes"] == 1000


def test_identify_hardlink_candidates() -> None:
    files = [
        {"path": "/srv/a/x.bin", "size_bytes": 2000, "sha256": SHA_A},
        {"path": "/srv/b/x.bin", "size_bytes": 2000, "sha256": SHA_A},
        {"path": "/srv/c/y.bin", "size_bytes": 1000, "sha256": SHA_B},
        {"path": "/mnt/e/c/y.bin", "size_bytes": 1000, "sha256": SHA_B},
    ]
    res = identify_hardlink_candidates(files)
    assert res["hardlinkable_group_count"] == 1
    assert res["cross_fs_group_count"] == 1
    assert res["hardlink_savings_bytes"] == 2000


def test_build_retention_plan_prefers_native_ext4() -> None:
    files = [
        {"path": "/mnt/e/short", "size_bytes": 400, "sha256": SHA_A},
        {"path": "/srv/project/native_file.bin", "size_bytes": 400, "sha256": SHA_A},
        {"path": "/srv/project/dup_file.bin", "size_bytes": 400, "sha256": SHA_A},
    ]
    res = build_retention_plan(files, prefer_tier="native_ext4")
    assert res["dry_run"] is True
    assert res["action_count"] == 2
    by_tgt = {a["target"]: a for a in res["actions"]}
    assert by_tgt["/mnt/e/short"]["suggested_action"] == "dry_run_remove"
    assert by_tgt["/srv/project/native_file.bin"]["suggested_action"] == "dry_run_hardlink"


def test_summarize_bloat_by_dir() -> None:
    files = [
        {"path": "/srv/app/a.bin", "size_bytes": 100, "sha256": SHA_A},
        {"path": "/srv/cache/a.bin", "size_bytes": 100, "sha256": SHA_A},
    ]
    res = summarize_bloat_by_dir(files, depth=2)
    assert res["total_wasted_bytes"] == 100
    assert res["hotspots"][0]["directory"] == "/srv/cache"


def test_min_size_filter() -> None:
    files = [
        {"path": "/srv/a", "size_bytes": 10, "sha256": SHA_A},
        {"path": "/srv/b", "size_bytes": 10, "sha256": SHA_A},
    ]
    assert find_duplicate_groups(files, min_size_bytes=50)["duplicate_group_count"] == 0


def test_invalid_sha256_rejected() -> None:
    with pytest.raises(ValueError):
        find_duplicate_groups([{"path": "/srv/a", "size_bytes": 10, "sha256": "bad"}])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("find_duplicate_groups", {"files": []})
    assert res["duplicate_group_count"] == 0
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
