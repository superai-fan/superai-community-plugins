"""Unit tests for wsl-distro-matrix."""

from __future__ import annotations

import json
import pytest

from src.wsl_distro_matrix import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_parity_matrix,
    check_version_policy,
    compare_toolchains,
    handle_tool_call,
    main,
    suggest_upgrade_plan,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-wsl-distro-matrix"
    assert {t["name"] for t in TOOL_SPEC} == {
        "compare_toolchains",
        "check_version_policy",
        "build_parity_matrix",
        "suggest_upgrade_plan",
    }


def test_compare_toolchains_aligned() -> None:
    snaps = {
        "host": {"python": "3.12.7", "git": "2.45.0"},
        "ubuntu": {"python": "3.12.7", "git": "2.45.0"},
    }
    res = compare_toolchains(snaps)
    assert res["parity_score"] == 100.0
    assert res["findings"] == []


def test_compare_toolchains_detects_major_minor_patch_missing() -> None:
    snaps = {
        "host": {"node": "20.11.0", "python": "3.12.7", "git": "2.45.1", "go": "1.22.5"},
        "ubuntu": {"node": "22.2.0", "python": "3.11.9", "git": "2.45.0"},
    }
    res = compare_toolchains(snaps)
    assert res["aligned_count"] == 0
    by_tool = {f["tool"]: f["skew_level"] for f in res["findings"]}
    assert by_tool == {"node": "major", "python": "minor", "git": "patch", "go": "missing"}


def test_check_version_policy() -> None:
    snaps = {
        "host": {"python": "3.12.7", "node": "20.12.0"},
        "debian": {"python": "3.11.8", "node": "22.0.0"},
    }
    res = check_version_policy(snaps, {"python": ">=3.12.0", "node": "^20.0.0"})
    assert res["compliant"] is False
    assert res["violation_count"] == 2

    ok = check_version_policy({"host": {"python": "3.12.7"}}, {"python": "~3.12.0"})
    assert ok["compliant"] is True


def test_build_parity_matrix_formats() -> None:
    snaps = {"host": {"git": "2.45.0"}, "ubuntu": {"git": "2.43.0"}}
    md = build_parity_matrix(snaps, output_format="markdown")
    assert "| Tool | host | ubuntu | Status |" in md["rendered"]
    assert "| git | 2.45.0 | 2.43.0 | skew |" in md["rendered"]

    csv_out = build_parity_matrix(snaps, output_format="csv")
    assert "tool,host,ubuntu,status" in csv_out["rendered"]

    js_out = build_parity_matrix(snaps, output_format="json")
    assert json.loads(js_out["rendered"])["envs"] == ["host", "ubuntu"]


def test_suggest_upgrade_plan() -> None:
    snaps = {
        "host": {"python": "3.12.7", "node": "20.11.0", "go": "1.22.5"},
        "ubuntu": {"python": "3.11.8", "node": "22.1.0"},
    }
    res = suggest_upgrade_plan(snaps, baseline="host")
    assert res["baseline"] == "host"
    assert res["action_count"] == 3
    by_tool = {a["tool"]: a["action"] for a in res["actions"]}
    assert by_tool == {"go": "install", "python": "upgrade", "node": "align_baseline_or_pin"}


def test_compare_toolchains_invalid_input() -> None:
    with pytest.raises(ValueError):
        compare_toolchains({})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("compare_toolchains", {"snapshots": {"a": {"git": "2.45.0"}}})
    assert res["parity_score"] == 100.0
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    with pytest.raises(ValueError):
        build_parity_matrix({"a": {"git": "1.0.0"}}, output_format="toml")
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
