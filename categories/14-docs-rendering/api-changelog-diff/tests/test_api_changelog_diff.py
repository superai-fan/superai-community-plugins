"""Unit tests for api-changelog-diff plugin."""

from __future__ import annotations

import json

import pytest

from src.api_changelog_diff import (
    PLUGIN_ID,
    TOOL_SPEC,
    classify_semver_bump,
    diff_api_catalogs,
    handle_tool_call,
    main,
    render_migration_guide_html,
    render_migration_guide_markdown,
)

OLD_EPS = [
    {"method": "GET", "path": "/v1/orders", "response_fields": {"id": "string", "total": "number"}, "required_params": ["tenant"], "status_codes": [200, 404]},
    {"method": "DELETE", "path": "/v1/legacy", "response_fields": {"ok": "boolean"}},
]

NEW_EPS = [
    {"method": "GET", "path": "/v1/orders", "response_fields": {"id": "integer", "currency": "string"}, "required_params": ["tenant", "region"], "status_codes": [200], "deprecated": True},
    {"method": "POST", "path": "/v2/orders", "response_fields": {"order_id": "string"}},
]


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-api-changelog-diff"
    assert {t["name"] for t in TOOL_SPEC} == {
        "diff_api_catalogs",
        "classify_semver_bump",
        "render_migration_guide_markdown",
        "render_migration_guide_html",
    }


def test_diff_api_catalogs_detects_breaking_and_additive() -> None:
    diff = diff_api_catalogs(OLD_EPS, NEW_EPS)
    assert diff["has_breaking"] is True
    b_codes = {c["code"] for c in diff["breaking_changes"]}
    assert "ENDPOINT_REMOVED" in b_codes
    assert "RESPONSE_FIELD_REMOVED" in b_codes
    assert "RESPONSE_FIELD_TYPE_CHANGED" in b_codes
    assert "REQUIRED_PARAM_ADDED" in b_codes
    assert "STATUS_CODE_REMOVED" in b_codes
    assert diff["deprecation_count"] == 1
    assert diff["additive_count"] >= 2


def test_classify_semver_bump_levels() -> None:
    assert classify_semver_bump(OLD_EPS, NEW_EPS)["bump"] == "major"
    assert classify_semver_bump(OLD_EPS, OLD_EPS)["bump"] == "patch"
    add_only = list(OLD_EPS) + [{"method": "GET", "path": "/v1/health"}]
    assert classify_semver_bump(OLD_EPS, add_only)["bump"] == "minor"


def test_render_migration_guide_markdown() -> None:
    out = render_migration_guide_markdown(OLD_EPS, NEW_EPS, from_version="1.2.0", to_version="2.0.0")
    assert out["bump"] == "major"
    assert "1.2.0 -> 2.0.0" in out["markdown"]
    assert "Breaking Changes" in out["markdown"]
    assert "Deprecations" in out["markdown"]


def test_render_migration_guide_html_zero_cdn_and_escaped() -> None:
    out = render_migration_guide_html(OLD_EPS, NEW_EPS, from_version="1.0", to_version="2.0<rc>")
    doc = out["html"]
    assert "<!DOCTYPE html>" in doc
    assert "https://" not in doc
    assert "<script" not in doc
    assert "2.0&lt;rc&gt;" in doc
    assert "ENDPOINT_REMOVED" in doc


def test_render_no_breaking_html() -> None:
    out = render_migration_guide_html(OLD_EPS, OLD_EPS)
    assert out["bump"] == "patch"
    assert "No breaking changes detected" in out["html"]


def test_diff_invalid_input_raises() -> None:
    with pytest.raises(ValueError, match="must be lists"):
        diff_api_catalogs({}, [])  # type: ignore[arg-type]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("classify_semver_bump", {"old_endpoints": OLD_EPS, "new_endpoints": NEW_EPS})
    assert out["bump"] == "major"
