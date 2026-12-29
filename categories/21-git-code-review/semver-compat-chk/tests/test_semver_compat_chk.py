"""Unit tests for semver_compat_chk."""

from __future__ import annotations

import json
import pytest

from src.semver_compat_chk import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_lockfile_drift,
    check_version_satisfies,
    detect_constraint_conflicts,
    handle_tool_call,
    lint_dependency_specs,
    main,
)


def test_check_version_satisfies_caret_tilde_and_range() -> None:
    assert check_version_satisfies("2.4.1", "^2.1.0")["satisfies"] is True
    assert check_version_satisfies("3.0.0", "^2.1.0")["satisfies"] is False
    assert check_version_satisfies("1.2.9", "~1.2.3")["satisfies"] is True
    assert check_version_satisfies("1.3.0", "~1.2.3")["satisfies"] is False
    assert check_version_satisfies("1.5.0", ">=1.0.0,<2.0.0")["satisfies"] is True
    assert check_version_satisfies("1.5.0", ">=1.0.0,!=1.5.0")["satisfies"] is False


def test_check_version_satisfies_zero_major_caret() -> None:
    assert check_version_satisfies("0.3.5", "^0.3.1")["satisfies"] is True
    assert check_version_satisfies("0.4.0", "^0.3.1")["satisfies"] is False


def test_detect_constraint_conflicts() -> None:
    res = detect_constraint_conflicts(
        {
            "lib-a": [">=1.0.0,<2.0.0", ">=2.5.0"],
            "lib-b": ["^1.2.0", ">=1.5.0,<1.9.0"],
            "lib-c": ["==1.0.0", "!=1.0.0"],
        }
    )
    assert res["has_conflicts"] is True
    assert res["conflict_count"] == 2
    pkgs = {c["package"] for c in res["conflicts"]}
    assert pkgs == {"lib-a", "lib-c"}


def test_lint_dependency_specs_flags_wildcards_and_prereleases() -> None:
    res = lint_dependency_specs(
        {
            "pkg-a": "*",
            "pkg-b": ">=1.0.0",
            "pkg-c": ">=1.0.0-alpha.1,<2.0.0",
            "pkg-d": "^1.2.0",
        }
    )
    rules = {(f["package"], f["rule"]) for f in res["findings"]}
    assert ("pkg-a", "unpinned_wildcard") in rules
    assert ("pkg-b", "missing_upper_bound") in rules
    assert ("pkg-c", "prerelease_constraint") in rules


def test_audit_lockfile_drift_detects_mismatch_missing_and_prerelease() -> None:
    res = audit_lockfile_drift(
        manifest_deps={"alpha": "^1.0.0", "beta": "^2.0.0", "gamma": ">=1.0.0,<2.0.0"},
        lockfile_pins={"alpha": "2.1.0", "gamma": "1.2.0-rc.1"},
    )
    assert res["in_sync"] is False
    assert res["drift_count"] == 1
    assert res["missing_from_lock"] == ["beta"]
    assert res["prerelease_leaks"][0]["package"] == "gamma"


def test_audit_lockfile_drift_clean() -> None:
    res = audit_lockfile_drift(
        manifest_deps={"alpha": "^1.0.0", "beta": "~2.3.0"},
        lockfile_pins={"alpha": "1.4.2", "beta": "2.3.8"},
    )
    assert res["in_sync"] is True


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        check_version_satisfies("not-a-ver", "^1.0.0")
    with pytest.raises(ValueError):
        detect_constraint_conflicts({"bad": "not-a-list"})  # type: ignore[dict-item]
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-semver-compat-chk"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("check_version_satisfies", {"version": "2.3.1", "constraint": "^2.1.0"})
    assert out["satisfies"] is True

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
