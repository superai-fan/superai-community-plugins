"""Unit tests for cross_os_ci_mat."""

from __future__ import annotations

import json
import pytest

from src.cross_os_ci_mat import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_matrix_coverage,
    estimate_matrix_cost,
    handle_tool_call,
    main,
    optimize_ci_matrix,
    render_matrix_yaml,
)


def test_optimize_ci_matrix_prunes_middle_secondary_versions() -> None:
    res = optimize_ci_matrix(
        oses=["ubuntu-24.04", "windows-2022", "macos-14"],
        runtimes=["3.11", "3.12", "3.13"],
        avg_job_minutes=5.0,
    )
    assert res["primary_os"] == "ubuntu-24.04"
    assert res["full_job_count"] == 9
    assert res["optimized_job_count"] == 7
    assert res["pruned_job_count"] == 2
    assert res["saved_billed_minutes"] == 60.0
    assert res["saved_cost_pct"] > 30.0
    pruned_pairs = {(j["os"], j["runtime"]) for j in res["pruned_jobs"]}
    assert pruned_pairs == {("windows-2022", "3.12"), ("macos-14", "3.12")}


def test_optimize_ci_matrix_max_only_on_secondary() -> None:
    res = optimize_ci_matrix(
        oses=["ubuntu-24.04", "macos-14"],
        runtimes=["3.10", "3.11", "3.12"],
        include_min_on_all=False,
    )
    assert res["optimized_job_count"] == 4
    assert {"os": "macos-14", "runtime": "3.12"} in res["kept_jobs"]
    assert {"os": "macos-14", "runtime": "3.10"} in res["pruned_jobs"]


def test_estimate_matrix_cost_multipliers_and_shares() -> None:
    res = estimate_matrix_cost(
        jobs=[
            {"os": "ubuntu-24.04", "runtime": "3.12", "minutes": 4},
            {"os": "windows-2022", "runtime": "3.12", "minutes": 4},
            {"os": "macos-14", "runtime": "3.12", "minutes": 4},
        ]
    )
    assert res["raw_minutes"] == 12.0
    assert res["billed_minutes"] == 52.0
    assert res["by_os_family"]["macos"]["billed_minutes"] == 40.0
    assert res["by_os_family"]["windows"]["billed_minutes"] == 8.0


def test_audit_matrix_coverage_flags_missing_dup_and_floating() -> None:
    res = audit_matrix_coverage(
        jobs=[
            {"os": "ubuntu-latest", "runtime": "3.12"},
            {"os": "ubuntu-latest", "runtime": "3.12"},
        ],
        required_oses=["ubuntu-latest", "windows-2022"],
        required_runtimes=["3.11", "3.12"],
    )
    codes = {f["code"] for f in res["findings"]}
    assert res["status"] == "fail"
    assert "DUPLICATE_MATRIX_JOB" in codes
    assert "FLOATING_OS_TAG" in codes
    assert "MISSING_REQUIRED_OS" in codes
    assert "MISSING_REQUIRED_RUNTIME" in codes


def test_audit_matrix_coverage_clean_pinned() -> None:
    res = audit_matrix_coverage(
        jobs=[
            {"os": "ubuntu-24.04", "runtime": "3.11"},
            {"os": "windows-2022", "runtime": "3.12"},
        ],
        required_oses=["ubuntu-24.04", "windows-2022"],
        required_runtimes=["3.11", "3.12"],
    )
    assert res["status"] == "pass"
    assert res["error_count"] == 0
    assert res["findings"] == []


def test_render_matrix_yaml_format() -> None:
    out = render_matrix_yaml(
        jobs=[
            {"os": "ubuntu-24.04", "runtime": "3.12"},
            {"os": "windows-2022", "runtime": "3.12"},
        ],
        runtime_key="node-version",
        fail_fast=True,
    )
    assert "fail-fast: true" in out["yaml"]
    assert 'node-version: "3.12"' in out["yaml"]


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="non-empty list"):
        optimize_ci_matrix([], ["3.12"])
    with pytest.raises(ValueError, match="positive"):
        estimate_matrix_cost([{"os": "ubuntu-24.04", "runtime": "3.12", "minutes": -1}])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nonexistent", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-cross-os-ci-mat"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("estimate_matrix_cost", {"jobs": [{"os": "ubuntu-24.04", "runtime": "3.12"}]})
    assert out["billed_minutes"] == 5.0
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
