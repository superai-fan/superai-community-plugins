"""Unit tests for code-dep-license."""

from __future__ import annotations

import json
import pytest

from src.code_dep_license import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_license_compatibility,
    explain_license_pair,
    handle_tool_call,
    main,
    render_license_matrix_md,
    summarize_license_obligations,
)


DEPS = [
    {"name": "fast-json", "license": "MIT"},
    {"name": "http-core", "license": "Apache-2.0"},
    {"name": "dual-lib", "license": "GPL-3.0-only OR MIT"},
    {"name": "combo-lib", "license": "MIT AND AGPL-3.0-only"},
    {"name": "mpl-pkg", "license": "MPL-2.0"},
]


def test_check_license_compatibility_handles_or_and_copyleft():
    res = check_license_compatibility("MIT", DEPS)
    assert res["passed"] is False
    by_name = {r["name"]: r["status"] for r in res["results"]}
    assert by_name["fast-json"] == "compatible"
    assert by_name["http-core"] == "compatible"
    assert by_name["dual-lib"] == "compatible"
    assert by_name["combo-lib"] == "conflict"
    assert by_name["mpl-pkg"] == "review"


def test_apache2_vs_gpl2_only_conflict():
    pair = explain_license_pair("GPL-2.0-only", "Apache-2.0")
    assert pair["status"] == "conflict"
    assert "conflict" in pair["reason"].lower()


def test_clean_permissive_deps_pass():
    res = check_license_compatibility("MIT", [{"name": "a", "license": "BSD-3-Clause"}, {"name": "b", "license": "ISC"}])
    assert res["passed"] is True
    assert res["compatible_count"] == 2


def test_unknown_license_blocked_unless_allowed():
    deps = [{"name": "mystery", "license": "Custom-X"}]
    assert check_license_compatibility("MIT", deps, allow_unknown=False)["passed"] is False
    assert check_license_compatibility("MIT", deps, allow_unknown=True)["passed"] is True


def test_summarize_license_obligations_collects_notice():
    ob = summarize_license_obligations(DEPS)
    assert "http-core" in ob["obligations"]["preserve_notice_file"]
    assert "mpl-pkg" in ob["obligations"]["disclose_modified_file_source"]


def test_render_license_matrix_md():
    rep = render_license_matrix_md("MIT", DEPS, project_name="super-app")
    md = rep["markdown"]
    assert "# License Compatibility Matrix: super-app" in md
    assert "BLOCKED" in md
    assert "Triggered Obligations" in md


def test_validation_errors():
    with pytest.raises(ValueError, match="non-empty"):
        check_license_compatibility("", DEPS)
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("explain_license_pair", {"target_license": "MIT", "dep_license": "Apache-2.0"})
    assert res["status"] == "compatible"
    assert PLUGIN_ID == "superai-code-dep-license"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "explain_license_pair",
        "check_license_compatibility",
        "summarize_license_obligations",
        "render_license_matrix_md",
    }
