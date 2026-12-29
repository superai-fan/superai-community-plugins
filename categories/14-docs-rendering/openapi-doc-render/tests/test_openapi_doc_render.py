"""Unit tests for openapi-doc-render plugin."""

from __future__ import annotations

import copy
import json

import pytest

from src.openapi_doc_render import (
    PLUGIN_ID,
    TOOL_SPEC,
    diff_openapi_specs,
    generate_sdk_snippets,
    handle_tool_call,
    main,
    render_api_docs,
    validate_openapi_spec,
)

SAMPLE_SPEC: dict = {
    "openapi": "3.0.3",
    "info": {
        "title": "Widget Service API",
        "version": "1.0.0",
        "description": "Manage widgets cleanly.",
    },
    "servers": [{"url": "https://api.example.com/v1"}],
    "paths": {
        "/widgets": {
            "get": {
                "operationId": "listWidgets",
                "tags": ["Widgets"],
                "summary": "List widgets",
                "parameters": [
                    {"name": "limit", "in": "query", "required": False, "schema": {"type": "integer"}}
                ],
                "responses": {"200": {"description": "OK"}},
            },
            "post": {
                "operationId": "createWidget",
                "tags": ["Widgets"],
                "summary": "Create widget",
                "requestBody": {
                    "content": {
                        "application/json": {
                            "schema": {"$ref": "#/components/schemas/WidgetInput"}
                        }
                    }
                },
                "responses": {"201": {"description": "Created"}},
            },
        },
        "/widgets/{widgetId}": {
            "get": {
                "operationId": "getWidget",
                "tags": ["Widgets"],
                "summary": "Get widget by ID",
                "parameters": [
                    {"name": "widgetId", "in": "path", "required": True, "schema": {"type": "string"}}
                ],
                "responses": {"200": {"description": "OK"}, "404": {"description": "Not Found"}},
            }
        },
    },
    "components": {
        "schemas": {
            "WidgetInput": {
                "type": "object",
                "required": ["name"],
                "properties": {
                    "name": {"type": "string", "example": "Bolt"},
                    "weight": {"type": "number", "example": 1.5},
                },
            }
        }
    },
}


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-openapi-doc-render"
    assert {t["name"] for t in TOOL_SPEC} == {
        "validate_openapi_spec",
        "render_api_docs",
        "generate_sdk_snippets",
        "diff_openapi_specs",
    }


def test_validate_openapi_spec_valid() -> None:
    res = validate_openapi_spec(SAMPLE_SPEC)
    assert res["valid"] is True
    assert res["operation_count"] == 3
    assert res["error_count"] == 0


def test_validate_openapi_spec_catches_errors() -> None:
    bad = {
        "openapi": "2.0",
        "info": {"title": ""},
        "paths": {
            "/orders/{orderId}": {
                "get": {
                    "operationId": "dup",
                    "parameters": [{"name": "x", "in": "path", "required": False}],
                    "responses": {},
                },
                "post": {
                    "operationId": "dup",
                    "responses": {"200": {"$ref": "#/components/responses/Missing"}},
                },
            }
        },
    }
    res = validate_openapi_spec(bad)
    assert res["valid"] is False
    msgs = " ".join(e["message"] for e in res["errors"])
    assert "Unsupported OpenAPI version" in msgs
    assert "Duplicate operationId" in msgs
    assert "orderId" in msgs
    assert "Unresolved local reference" in msgs


def test_render_api_docs_markdown_and_html() -> None:
    md_res = render_api_docs(SAMPLE_SPEC, fmt="markdown")
    assert "# Widget Service API (v1.0.0)" in md_res["content"]
    assert "`GET /widgets`" in md_res["content"]
    assert '"name": "Bolt"' in md_res["content"]

    html_res = render_api_docs(SAMPLE_SPEC, fmt="html")
    doc = html_res["content"]
    assert "<!DOCTYPE html>" in doc
    assert "<script" not in doc
    assert "https://api.example.com/v1" in doc
    assert "GET" in doc and "POST" in doc


def test_render_api_docs_escapes_html() -> None:
    xss_spec = copy.deepcopy(SAMPLE_SPEC)
    xss_spec["info"]["title"] = "API <script>alert(1)</script>"
    doc = render_api_docs(xss_spec, fmt="html")["content"]
    assert "<script>" not in doc
    assert "&lt;script&gt;" in doc


def test_generate_sdk_snippets_python_and_ts() -> None:
    res = generate_sdk_snippets(SAMPLE_SPEC, language="both", path_filter="/widgets/{widgetId}", method_filter="get")
    assert res["count"] == 1
    snip = res["snippets"][0]
    assert "def get_widget(" in snip["python"]
    assert "https://api.example.com/v1/widgets/{widget_id}" in snip["python"]
    assert "export function getWidget(" in snip["typescript"]
    assert "encodeURIComponent(widgetId)" in snip["typescript"]


def test_diff_openapi_specs_detects_breaking_and_additive() -> None:
    new_spec = copy.deepcopy(SAMPLE_SPEC)
    del new_spec["paths"]["/widgets/{widgetId}"]
    new_spec["paths"]["/widgets"]["get"]["parameters"][0]["required"] = True
    new_spec["components"]["schemas"]["WidgetInput"]["required"].append("weight")
    del new_spec["components"]["schemas"]["WidgetInput"]["properties"]["weight"]
    new_spec["paths"]["/health"] = {"get": {"responses": {"200": {"description": "OK"}}}}

    diff = diff_openapi_specs(SAMPLE_SPEC, new_spec)
    assert diff["has_breaking_changes"] is True
    b_types = {c["type"] for c in diff["breaking_changes"]}
    assert "OPERATION_REMOVED" in b_types
    assert "PARAM_MADE_REQUIRED" in b_types
    assert "REQUIRED_BODY_FIELD_ADDED" in b_types
    assert "SCHEMA_PROP_REMOVED" in b_types
    nb_types = {c["type"] for c in diff["non_breaking_changes"]}
    assert "OPERATION_ADDED" in nb_types


def test_render_invalid_format_raises() -> None:
    with pytest.raises(ValueError, match="Unsupported output format"):
        render_api_docs(SAMPLE_SPEC, fmt="pdf")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    checked = handle_tool_call("validate_openapi_spec", {"spec": SAMPLE_SPEC})
    assert checked["valid"] is True
