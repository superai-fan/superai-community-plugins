"""Unit tests for api-postman-conv plugin."""

from __future__ import annotations

import json

import pytest

from src.api_postman_conv import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_smoke_checklist_markdown,
    convert_to_collection,
    export_environment_vars,
    handle_tool_call,
    main,
    summarize_collection,
)

SAMPLE_SPEC = {
    "openapi": "3.0.3",
    "info": {"title": "Orders API", "version": "1.2.0"},
    "servers": [{"url": "https://api.example.com/v1"}],
    "paths": {
        "/orders": {
            "post": {
                "operationId": "createOrder",
                "tags": ["Orders"],
                "summary": "Create order",
                "security": [{"bearerAuth": []}],
                "requestBody": {
                    "content": {
                        "application/json": {
                            "schema": {"$ref": "#/components/schemas/OrderInput"}
                        }
                    }
                },
                "responses": {"201": {"description": "Created"}, "400": {"description": "Bad"}},
            }
        },
        "/orders/{orderId}": {
            "get": {
                "operationId": "getOrder",
                "tags": ["Orders"],
                "parameters": [{"name": "orderId", "in": "path", "required": True, "schema": {"type": "string"}}],
                "responses": {"200": {"description": "OK"}},
            }
        },
        "/health": {
            "get": {
                "operationId": "healthCheck",
                "tags": ["System"],
                "responses": {"200": {"description": "Healthy"}},
            }
        },
    },
    "components": {
        "schemas": {
            "OrderInput": {
                "type": "object",
                "properties": {
                    "sku": {"type": "string", "example": "SKU-01"},
                    "qty": {"type": "integer", "example": 2},
                },
            }
        }
    },
}


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-api-postman-conv"
    assert {t["name"] for t in TOOL_SPEC} == {
        "convert_to_collection",
        "build_smoke_checklist_markdown",
        "export_environment_vars",
        "summarize_collection",
    }


def test_convert_to_collection_folders_and_sample_body() -> None:
    out = convert_to_collection(SAMPLE_SPEC)
    assert out["folder_count"] == 2
    assert out["operation_count"] == 3
    orders_folder = out["collection"]["folders"][0]
    create_item = orders_folder["items"][0]
    assert create_item["json_body"] == {"sku": "SKU-01", "qty": 2}
    assert create_item["auth_required"] is True


def test_export_environment_vars() -> None:
    env = export_environment_vars(SAMPLE_SPEC, env_name="staging")
    keys = [v["key"] for v in env["values"]]
    assert "BASE_URL" in keys
    assert "AUTH_TOKEN" in keys
    assert "ORDERID" in keys


def test_build_smoke_checklist_markdown() -> None:
    out = build_smoke_checklist_markdown(SAMPLE_SPEC)
    md = out["markdown"]
    assert "# Orders API Smoke-Test Checklist" in md
    assert "`POST`" in md
    assert "`orderId`" in md


def test_summarize_collection_counts() -> None:
    s = summarize_collection(SAMPLE_SPEC)
    assert s["operation_count"] == 3
    assert s["authenticated_count"] == 1
    assert s["public_count"] == 2
    assert s["body_operation_count"] == 1
    assert s["by_method"] == {"POST": 1, "GET": 2}


def test_safe_base_url_fallback() -> None:
    spec = {"openapi": "3.0.3", "info": {"title": "X"}, "servers": [{"url": "ftp://bad.example.com"}], "paths": {"/a": {"get": {"responses": {"200": {}}}}}}
    env = export_environment_vars(spec)
    assert env["values"][0]["value"] == "https://api.example.com"


def test_invalid_spec_raises() -> None:
    with pytest.raises(ValueError, match="must be a dict"):
        convert_to_collection("bad")  # type: ignore[arg-type]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("summarize_collection", {"spec": SAMPLE_SPEC})
    assert out["operation_count"] == 3
