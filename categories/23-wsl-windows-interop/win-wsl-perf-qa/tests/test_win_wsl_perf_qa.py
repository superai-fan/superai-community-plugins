"""Unit tests for win-wsl-perf-qa."""

from __future__ import annotations

import json
import pytest

from src.win_wsl_perf_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_build_manifest,
    check_inotify_budget,
    estimate_migration_speedup,
    handle_tool_call,
    main,
    recommend_watcher_ignores,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-win-wsl-perf-qa"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_build_manifest",
        "check_inotify_budget",
        "estimate_migration_speedup",
        "recommend_watcher_ignores",
    }


def test_audit_build_manifest_clean_native() -> None:
    res = audit_build_manifest([{"path": "/srv/app/src", "file_count": 400, "churn": "low"}])
    assert res["perf_score"] == 100
    assert res["cross_fs_files"] == 0


def test_audit_build_manifest_flags_mnt_and_hot_dirs() -> None:
    entries = [
        {"path": "/mnt/e/app/node_modules", "file_count": 30000, "churn": "high"},
        {"path": "/mnt/e/app/docs", "file_count": 100, "churn": "low"},
        {"path": "/srv/app/target", "file_count": 8000, "churn": "medium"},
    ]
    res = audit_build_manifest(entries, file_count_warn=5000)
    codes = {f["code"] for f in res["findings"]}
    assert {"MNT_HIGH_CHURN_BOTTLENECK", "MNT_BUILD_PATH", "LARGE_HOT_DIR_WATCHED"} <= codes
    assert res["cross_fs_files"] == 30100


def test_check_inotify_budget_exhausted_and_excluded() -> None:
    entries = [
        {"path": "/srv/app/node_modules", "dir_count": 9000},
        {"path": "/srv/app/src", "dir_count": 500},
    ]
    raw = check_inotify_budget(entries, max_user_watches=8192, exclude_hot_dirs=False)
    assert raw["status"] == "exhausted"

    opt = check_inotify_budget(entries, max_user_watches=8192, exclude_hot_dirs=True)
    assert opt["status"] == "healthy"
    assert opt["excluded_watches"] == 9000


def test_estimate_migration_speedup() -> None:
    entries = [
        {"path": "/mnt/e/app/node_modules", "file_count": 30000, "build_seconds": 40, "churn": "high"},
        {"path": "/srv/app/src", "file_count": 500, "build_seconds": 5, "churn": "low"},
    ]
    res = estimate_migration_speedup(entries)
    assert res["current_build_seconds"] == 45.0
    assert res["estimated_speedup_x"] > 2.5
    assert res["estimated_saved_seconds"] > 25.0


def test_recommend_watcher_ignores() -> None:
    entries = [
        {"path": "/mnt/e/app/node_modules", "file_count": 10000},
        {"path": "/srv/app/.git", "file_count": 500},
        {"path": "/srv/app/src", "file_count": 200},
    ]
    res = recommend_watcher_ignores(entries)
    assert res["detected_hot_dirs"] == [".git", "node_modules"]
    assert "**/node_modules/**" in res["ignore_globs"]


def test_check_inotify_budget_invalid_limit() -> None:
    with pytest.raises(ValueError):
        check_inotify_budget([], max_user_watches=0)


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("recommend_watcher_ignores", {"entries": [{"path": "/srv/a/dist"}]})
    assert res["pattern_count"] == 1
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
