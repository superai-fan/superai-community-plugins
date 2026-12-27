"""Tests for openapi-diff-guard plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import openapi_diff_guard as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def _sample_v1() -> dict:
    return {
        "openapi": "3.0.3",
        "info": {"title": "Orders API", "version": "1.0.0"},
        "servers": [{"url": "https://api.example.com/v1"}],
        "components": {
            "securitySchemes": {"bearerAuth": {"type": "http", "scheme": "bearer"}},
            "schemas": {
                "OrderInput": {
                    "type": "object",
                    "required": ["item"],
                    "properties": {
                        "item": {"type": "string"},
                        "status": {"type": "string", "enum": ["draft", "pending", "paid"]},
                        "qty": {"type": "integer"},
                    },
                },
            },
        },
        "security": [{"bearerAuth": []}],
        "paths": {
            "/orders/{id}": {
                "get": {
                    "operationId": "getOrder",
                    "parameters": [{"name": "id", "in": "path", "required": True, "schema": {"type": "string"}}],
                    "responses": {"200": {"description": "OK"}, "404": {"description": "Missing"}},
                },
                "delete": {
                    "operationId": "deleteOrder",
                    "parameters": [{"name": "id", "in": "path", "required": True, "schema": {"type": "string"}}],
                    "responses": {"204": {"description": "Deleted"}},
                },
            },
            "/orders": {
                "post": {
                    "operationId": "createOrder",
                    "requestBody": {
                        "required": True,
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/OrderInput"}}},
                    },
                    "responses": {"201": {"description": "Created"}},
                },
            },
        },
    }


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-openapi-diff-guard"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_validate_spec_happy_and_json_string() -> None:
    out = mod.handle_tool("validate_spec", {"spec": json.dumps(_sample_v1())})
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["valid"] is True
    assert out["result"]["operation_count"] == 3


def test_validate_spec_catches_errors() -> None:
    bad = {
        "openapi": "2.0",
        "info": {"title": "Broken"},
        "paths": {
            "orders/{id}": {
                "get": {"operationId": "dup", "responses": {}},
                "post": {
                    "operationId": "dup",
                    "requestBody": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/Missing"}}}},
                    "responses": {"200": {"description": "ok"}},
                },
            }
        },
    }
    res = mod.validate_spec(bad)
    assert res["valid"] is False
    codes = {e["code"] for e in res["errors"]}
    assert {"OA001", "OA004", "OA006", "OA007", "OA008", "OA010", "OA011"}.issubset(codes)


def test_diff_specs_detects_breaking_changes() -> None:
    v1 = _sample_v1()
    v2 = json.loads(json.dumps(v1))
    del v2["paths"]["/orders/{id}"]["delete"]
    del v2["paths"]["/orders/{id}"]["get"]["responses"]["404"]
    schema = v2["components"]["schemas"]["OrderInput"]
    schema["required"].append("qty")
    schema["properties"]["status"]["enum"] = ["draft", "paid"]
    schema["properties"]["qty"]["type"] = "string"

    out = mod.handle_tool("diff_specs", {"old_spec": v1, "new_spec": v2})
    assert out["ok"] is True
    res = out["result"]
    assert res["semver_impact"] == "major"
    codes = {c["code"] for c in res["breaking"]}
    assert {"operation_removed", "response_code_removed", "required_field_added", "enum_removed", "type_changed"}.issubset(codes)


def test_diff_specs_additive_only_is_minor() -> None:
    v1 = _sample_v1()
    v2 = json.loads(json.dumps(v1))
    v2["paths"]["/health"] = {"get": {"operationId": "health", "responses": {"200": {"description": "ok"}}}}
    v2["paths"]["/orders/{id}"]["get"]["deprecated"] = True

    out = mod.handle_tool("classify_semver", {"old_spec": v1, "new_spec": v2})
    assert out["ok"] is True
    assert out["result"]["recommended_bump"] == "minor"
    assert out["result"]["deprecation_count"] == 1
    assert out["result"]["breaking_count"] == 0


def test_generate_changelog_markdown() -> None:
    v1 = _sample_v1()
    v2 = json.loads(json.dumps(v1))
    v2["paths"]["/ping"] = {"get": {"operationId": "ping", "responses": {"200": {"description": "pong"}}}}
    out = mod.handle_tool("generate_changelog", {"old_spec": v1, "new_spec": v2, "title": "Orders v1.1"})
    assert out["ok"] is True
    md = out["result"]["markdown"]
    assert "# Orders v1.1" in md
    assert "GET /ping" in md
    assert "`minor`" in md


def test_audit_security_coverage_flags_http_and_open_post() -> None:
    spec = {
        "openapi": "3.0.3",
        "info": {"title": "Weak API", "version": "1.0.0"},
        "servers": [{"url": "http://api.example.com"}],
        "paths": {
            "/items": {
                "post": {"operationId": "createItem", "responses": {"201": {"description": "ok"}}},
                "get": {"operationId": "listItems", "security": [{"unknownKey": []}], "responses": {"200": {"description": "ok"}}},
            }
        },
    }
    out = mod.handle_tool("audit_security_coverage", {"spec": spec})
    assert out["ok"] is True
    assert out["result"]["unprotected_mutating"] == ["POST /items"]
    assert out["result"]["finding_count"] == 3


def test_error_handling_invalid_inputs() -> None:
    assert mod.handle_tool("validate_spec", {"spec": "{bad"})["ok"] is False
    assert mod.handle_tool("diff_specs", {"old_spec": [], "new_spec": {}})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    spec = {"openapi": "3.0.3", "info": {"title": "Mini", "version": "1.0.0"}, "paths": {}}
    assert mod.main(["--tool", "validate_spec", "--args", json.dumps({"spec": spec})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["valid"] is True
