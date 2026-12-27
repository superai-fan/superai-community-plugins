"""Unit tests for api-field-naming plugin."""

from __future__ import annotations

import json

import pytest

from src.api_field_naming import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_schema_naming,
    convert_field_names,
    detect_dominant_case,
    handle_tool_call,
    main,
    render_naming_report_markdown,
)

OPENAPI_DOC = {
    "components": {
        "schemas": {
            "User": {
                "type": "object",
                "properties": {
                    "user_id": {"type": "string"},
                    "createdAt": {"type": "string"},
                    "verified": {"type": "boolean"},
                    "role": {"type": "array", "items": {"type": "string"}},
                    "is_active": {"type": "boolean"},
                    "tags": {"type": "array", "items": {"type": "string"}},
                },
            }
        }
    }
}


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-api-field-naming"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_schema_naming",
        "detect_dominant_case",
        "convert_field_names",
        "render_naming_report_markdown",
    }


def test_audit_schema_naming_flags_issues() -> None:
    res = audit_schema_naming(OPENAPI_DOC, style="snake_case")
    assert res["field_count"] == 6
    codes = {i["code"] for i in res["issues"]}
    assert codes == {"case_mismatch", "missing_bool_prefix", "singular_array_name"}


def test_audit_clean_schema() -> None:
    clean = {
        "type": "object",
        "properties": {
            "order_id": {"type": "string"},
            "is_paid": {"type": "boolean"},
            "items": {"type": "array", "items": {"type": "string"}},
        },
    }
    res = audit_schema_naming(clean, style="snake_case")
    assert res["issue_count"] == 0
    assert res["score"] == 100.0


def test_detect_dominant_case() -> None:
    dom = detect_dominant_case(OPENAPI_DOC)
    assert dom["dominant_case"] == "snake_case"
    assert dom["field_count"] == 6


def test_convert_field_names() -> None:
    res = convert_field_names(["user_id", "createdAt", "order-total"], "camelCase")
    assert res["mapping"] == {
        "user_id": "userId",
        "createdAt": "createdAt",
        "order-total": "orderTotal",
    }
    assert res["changed_count"] == 2


def test_render_naming_report_markdown() -> None:
    rep = render_naming_report_markdown(OPENAPI_DOC, style="snake_case", title="User Schema QA")
    assert "# User Schema QA" in rep["markdown"]
    assert "`created_at`" in rep["markdown"]


def test_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError, match="Unsupported style"):
        audit_schema_naming({}, style="PascalCase")
    with pytest.raises(ValueError, match="must be a dict"):
        detect_dominant_case("bad")  # type: ignore[arg-type]


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("convert_field_names", {"names": ["firstName"], "target_style": "snake_case"})
    assert res["mapping"]["firstName"] == "first_name"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
