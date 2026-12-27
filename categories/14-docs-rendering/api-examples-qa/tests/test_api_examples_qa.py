"""Unit tests for api-examples-qa plugin."""

from __future__ import annotations

import json

import pytest

from src.api_examples_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    find_missing_examples,
    handle_tool_call,
    main,
    render_example_qa_report,
    validate_openapi_examples,
    validate_payload_against_schema,
)

SPEC = {
    "openapi": "3.0.3",
    "info": {"title": "Orders API", "version": "1.0.0"},
    "components": {
        "schemas": {
            "Order": {
                "type": "object",
                "required": ["id", "status", "amount"],
                "properties": {
                    "id": {"type": "string", "minLength": 2},
                    "status": {"type": "string", "enum": ["new", "paid", "shipped"]},
                    "amount": {"type": "number", "minimum": 0},
                },
                "additionalProperties": False,
            }
        }
    },
    "paths": {
        "/orders": {
            "post": {
                "requestBody": {
                    "content": {
                        "application/json": {
                            "schema": {"$ref": "#/components/schemas/Order"},
                            "example": {"id": "o1", "status": "paid", "amount": 42.5},
                        }
                    }
                },
                "responses": {
                    "201": {
                        "content": {
                            "application/json": {
                                "schema": {"$ref": "#/components/schemas/Order"},
                                "example": {"id": "o", "status": "invalid", "amount": -5, "extra": True},
                            }
                        }
                    },
                    "400": {
                        "content": {
                            "application/json": {
                                "schema": {"type": "object", "properties": {"error": {"type": "string"}}}
                            }
                        }
                    },
                },
            }
        }
    },
}


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-api-examples-qa"
    assert {t["name"] for t in TOOL_SPEC} == {
        "validate_openapi_examples",
        "validate_payload_against_schema",
        "find_missing_examples",
        "render_example_qa_report",
    }


def test_validate_openapi_examples_finds_drift() -> None:
    res = validate_openapi_examples(SPEC)
    assert res["valid"] is False
    assert res["examples_checked"] == 2
    assert res["examples_failed"] == 1
    codes = {e["code"] for e in res["findings"][0]["errors"]}
    assert codes == {"min_length", "enum_mismatch", "minimum", "additional_property"}


def test_validate_payload_required_and_nullable() -> None:
    schema = {
        "type": "object",
        "required": ["name"],
        "properties": {"name": {"type": "string"}, "note": {"type": "string", "nullable": True}},
    }
    ok = validate_payload_against_schema({"name": "Alice", "note": None}, schema)
    assert ok["valid"] is True
    bad = validate_payload_against_schema({"note": 123}, schema)
    assert bad["valid"] is False
    assert {e["code"] for e in bad["errors"]} == {"missing_required", "type_mismatch"}


def test_validate_payload_array_items() -> None:
    res = validate_payload_against_schema([1, "two"], {"type": "array", "items": {"type": "integer"}})
    assert res["valid"] is False
    assert res["errors"][0]["path"] == "$[1]"


def test_find_missing_examples() -> None:
    cov = find_missing_examples(SPEC)
    assert cov["total_json_slots"] == 3
    assert cov["missing_count"] == 1
    assert cov["missing"] == ["POST /orders response 400"]


def test_render_example_qa_report() -> None:
    rep = render_example_qa_report(SPEC, title="Orders QA")
    assert rep["valid"] is False
    assert "# Orders QA" in rep["markdown"]
    assert "enum_mismatch" in rep["markdown"]
    assert "POST /orders response 400" in rep["markdown"]


def test_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError, match="must be a dict"):
        validate_openapi_examples("bad")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="must be a dict"):
        validate_payload_against_schema({}, "bad")  # type: ignore[arg-type]


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("find_missing_examples", {"spec": SPEC})
    assert res["missing_count"] == 1
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
