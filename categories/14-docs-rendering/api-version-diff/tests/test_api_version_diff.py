"""Unit tests for api-version-diff plugin."""

from __future__ import annotations

import json

import pytest

from src.api_version_diff import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_deprecation_sunset,
    build_version_matrix,
    diff_two_versions,
    handle_tool_call,
    main,
    render_version_matrix_markdown,
)

V1 = {
    "paths": {
        "/orders": {"get": {"parameters": [{"name": "limit", "required": False}]}},
        "/legacy": {"post": {"deprecated": True, "x-sunset": "2026-12-01", "x-replacement": "POST /orders"}},
    }
}

V2 = {
    "paths": {
        "/orders": {
            "get": {
                "deprecated": True,
                "x-sunset": "2027-06-01",
                "parameters": [{"name": "page_size", "required": True}],
            }
        },
        "/v2/orders": {"post": {}},
    }
}


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-api-version-diff"
    assert {t["name"] for t in TOOL_SPEC} == {
        "build_version_matrix",
        "diff_two_versions",
        "audit_deprecation_sunset",
        "render_version_matrix_markdown",
    }


def test_build_version_matrix() -> None:
    mat = build_version_matrix({"v1": V1, "v2": V2})
    assert mat["operation_count"] == 3
    by_op = {r["operation"]: r["statuses"] for r in mat["matrix"]}
    assert by_op["GET /orders"] == {"v1": "active", "v2": "deprecated"}
    assert by_op["POST /legacy"] == {"v1": "deprecated", "v2": "absent"}
    assert by_op["POST /v2/orders"] == {"v1": "absent", "v2": "active"}


def test_diff_two_versions() -> None:
    diff = diff_two_versions(V1, V2, "v1", "v2")
    assert diff["added_operations"] == ["POST /v2/orders"]
    assert diff["removed_operations"] == ["POST /legacy"]
    assert diff["newly_deprecated"] == ["GET /orders"]
    assert diff["breaking_change_count"] == 3


def test_audit_deprecation_sunset() -> None:
    res = audit_deprecation_sunset({"v1": V1, "v2": V2}, as_of="2026-12-26")
    assert res["deprecated_count"] == 2
    assert res["overdue_count"] == 1
    assert res["missing_sunset_count"] == 0


def test_audit_missing_sunset() -> None:
    res = audit_deprecation_sunset({"v1": {"paths": {"/x": {"get": {"deprecated": True}}}}})
    assert res["missing_sunset_count"] == 1


def test_render_version_matrix_markdown() -> None:
    rep = render_version_matrix_markdown({"v1": V1, "v2": V2}, title="Orders Versions")
    assert "# Orders Versions" in rep["markdown"]
    assert "## Deprecation Schedule" in rep["markdown"]
    assert "POST /orders" in rep["markdown"]


def test_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError, match="non-empty dict"):
        build_version_matrix({})
    with pytest.raises(ValueError, match="must be a dict"):
        diff_two_versions("bad", V2)  # type: ignore[arg-type]


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("build_version_matrix", {"versions": {"v1": V1, "v2": V2}})
    assert res["operation_count"] == 3
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
