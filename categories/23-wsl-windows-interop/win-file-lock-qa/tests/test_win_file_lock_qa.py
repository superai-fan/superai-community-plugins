"""Unit tests for win-file-lock-qa."""

from __future__ import annotations

import json
import pytest

from src.win_file_lock_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_build_races,
    detect_lock_contention,
    handle_tool_call,
    main,
    plan_safe_waves,
    summarize_artifact_owners,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-win-file-lock-qa"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_build_races",
        "detect_lock_contention",
        "plan_safe_waves",
        "summarize_artifact_owners",
    }


def test_audit_build_races_clean_ordered() -> None:
    jobs = [
        {"name": "gen", "writes": ["dist/data.json"]},
        {"name": "pack", "reads": ["dist/data.json"], "writes": ["dist/app.tgz"], "depends_on": ["gen"]},
    ]
    res = audit_build_races(jobs)
    assert res["safe"] is True
    assert res["finding_count"] == 0


def test_audit_build_races_detects_all_conflicts() -> None:
    jobs = [
        {"name": "a", "writes": ["dist/App.js", "dist/out"], "reads": ["shared.txt"]},
        {"name": "b", "writes": ["dist/app.js", "dist/out/sub", "shared.txt"]},
    ]
    res = audit_build_races(jobs)
    assert res["safe"] is False
    codes = {f["code"] for f in res["findings"]}
    assert {"CASE_COLLISION_WRITE_RACE", "NESTED_WRITE_RACE", "READ_WRITE_RACE"} <= codes


def test_detect_lock_contention() -> None:
    jobs = [
        {"name": "a", "locks": ["/mnt/e/cache/build.lock"]},
        {"name": "b", "locks": ["/mnt/e/cache/build.lock"]},
    ]
    res = detect_lock_contention(jobs)
    codes = {f["code"] for f in res["findings"]}
    assert {"CROSS_FS_LOCKFILE_RISK", "SHARED_LOCK_CONTENTION"} <= codes


def test_plan_safe_waves() -> None:
    jobs = [
        {"name": "a", "writes": ["dist/shared"]},
        {"name": "b", "writes": ["dist/shared"]},
        {"name": "c", "writes": ["dist/c"]},
    ]
    res = plan_safe_waves(jobs)
    assert res["wave_count"] == 2
    assert res["waves"][0] == ["a", "c"]
    assert res["waves"][1] == ["b"]


def test_plan_safe_waves_detects_cycle() -> None:
    jobs = [
        {"name": "x", "depends_on": ["y"]},
        {"name": "y", "depends_on": ["x"]},
    ]
    with pytest.raises(ValueError):
        plan_safe_waves(jobs)


def test_summarize_artifact_owners() -> None:
    jobs = [
        {"name": "a", "writes": ["dist/x.js", "dist/a.js"]},
        {"name": "b", "writes": ["dist/x.js"]},
    ]
    res = summarize_artifact_owners(jobs)
    assert res["artifact_count"] == 2
    assert res["shared_artifact_count"] == 1
    assert res["shared_artifacts"]["dist/x.js"] == ["a", "b"]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("summarize_artifact_owners", {"jobs": []})
    assert res["artifact_count"] == 0
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
