"""Unit tests for api-error-matrix plugin."""

from __future__ import annotations

import json

import pytest

from src.api_error_matrix import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_error_coverage,
    build_status_matrix,
    classify_retryability,
    handle_tool_call,
    main,
    render_error_matrix_markdown,
)

SPEC = {
    "openapi": "3.0.3",
    "security": [{"bearer": []}],
    "components": {
        "schemas": {
            "ApiError": {
                "type": "object",
                "properties": {
                    "code": {"type": "string"},
                    "message": {"type": "string"},
                    "retryable": {"type": "boolean"},
                },
            }
        }
    },
    "paths": {
        "/orders": {
            "get": {
                "responses": {
                    "200": {"description": "OK"},
                    "400": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/ApiError"}}}},
                    "401": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/ApiError"}}}},
                    "429": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/ApiError"}}}},
                    "500": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/ApiError"}}}},
                }
            },
            "post": {
                "responses": {
                    "201": {"description": "Created"},
                    "400": {"content": {"application/json": {"schema": {"type": "object", "properties": {"msg": {"type": "string"}}}}}},
                }
            },
        }
    },
}


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-api-error-matrix"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_error_coverage",
        "build_status_matrix",
        "classify_retryability",
        "render_error_matrix_markdown",
    }


def test_audit_error_coverage_flags_missing_and_envelope() -> None:
    res = audit_error_coverage(SPEC, required_envelope_fields=["code", "message", "retryable"])
    assert res["valid"] is False
    assert res["operation_count"] == 2
    codes = {i["code"] for i in res["issues"]}
    assert codes == {"missing_error_status", "incomplete_envelope"}


def test_audit_error_coverage_clean_unsecured() -> None:
    clean = {
        "paths": {
            "/health": {
                "get": {
                    "responses": {
                        "200": {},
                        "400": {"content": {"application/json": {"schema": {"type": "object", "properties": {"code": {}, "message": {}}}}}},
                        "429": {"content": {"application/json": {"schema": {"type": "object", "properties": {"code": {}, "message": {}}}}}},
                        "500": {"content": {"application/json": {"schema": {"type": "object", "properties": {"code": {}, "message": {}}}}}},
                    }
                }
            }
        }
    }
    res = audit_error_coverage(clean)
    assert res["valid"] is True
    assert res["coverage_pct"] == 100.0


def test_build_status_matrix() -> None:
    mat = build_status_matrix(SPEC)
    assert mat["operation_count"] == 2
    assert "429" in mat["status_codes"]
    assert mat["status_counts"]["400"] == 2


def test_classify_retryability() -> None:
    res = classify_retryability(SPEC)
    by_s = {e["status"]: e for e in res["classifications"]}
    assert by_s["429"]["retryable"] is True
    assert by_s["429"]["policy"] == "exponential_backoff"
    assert by_s["400"]["retryable"] is False


def test_render_error_matrix_markdown() -> None:
    out = render_error_matrix_markdown(SPEC, title="Orders Error Matrix")
    assert "# Orders Error Matrix" in out["markdown"]
    assert "| `GET /orders` |" in out["markdown"]


def test_invalid_spec_raises() -> None:
    with pytest.raises(ValueError, match="must be a dict"):
        build_status_matrix("bad")  # type: ignore[arg-type]


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("classify_retryability", {"spec": SPEC})
    assert res["retryable_count"] == 2
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
