"""Unit tests for schema_mig_diff."""

from __future__ import annotations

import json
import pytest

from src.schema_mig_diff import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_enum_and_bounds,
    diff_json_schemas,
    evaluate_contract_gate,
    handle_tool_call,
    main,
    render_schema_diff_md,
)

OLD_SCHEMA = {
    "type": "object",
    "required": ["id"],
    "properties": {
        "id": {"type": "string", "minLength": 1},
        "status": {"type": "string", "enum": ["open", "closed", "pending"]},
        "retries": {"type": "integer", "maximum": 10},
        "legacy": {"type": "string"},
    },
}

NEW_BREAKING = {
    "type": "object",
    "required": ["id", "status"],
    "additionalProperties": False,
    "properties": {
        "id": {"type": "string", "minLength": 5},
        "status": {"type": "string", "enum": ["open", "closed"]},
        "retries": {"type": "number", "maximum": 5},
        "note": {"type": "string"},
    },
}


def test_diff_json_schemas_detects_breaking_and_minor() -> None:
    res = diff_json_schemas(OLD_SCHEMA, NEW_BREAKING)
    assert res["has_breaking_changes"] is True
    kinds = {c["kind"] for c in res["changes"]}
    assert {
        "required_field_added",
        "property_removed",
        "property_added",
        "enum_value_removed",
        "lower_bound_tightened",
        "upper_bound_tightened",
        "type_narrowed",
        "additional_properties_disallowed",
    } <= kinds


def test_diff_compatible_addition() -> None:
    new_s = {
        **OLD_SCHEMA,
        "properties": {**OLD_SCHEMA["properties"], "extra": {"type": "boolean"}},
    }
    res = evaluate_contract_gate(OLD_SCHEMA, new_s)
    assert res["decision"] == "pass"
    assert res["compatible"] is True
    assert res["recommended_bump"] == "minor"


def test_diff_identical_schemas() -> None:
    res = evaluate_contract_gate(OLD_SCHEMA, OLD_SCHEMA)
    assert res["decision"] == "pass"
    assert res["recommended_bump"] == "none"


def test_check_enum_and_bounds() -> None:
    res = check_enum_and_bounds(OLD_SCHEMA, NEW_BREAKING)
    assert res["breaking_count"] == 3


def test_render_schema_diff_md() -> None:
    rep = render_schema_diff_md(OLD_SCHEMA, NEW_BREAKING, contract_name="orders")
    assert "BLOCK" in rep["markdown"]
    assert "Breaking Changes" in rep["markdown"]
    assert "Compatible Changes" in rep["markdown"]


def test_array_items_diff() -> None:
    old = {"type": "array", "items": {"type": "string"}}
    new = {"type": "array", "items": {"type": "integer"}}
    res = diff_json_schemas(old, new)
    assert res["has_breaking_changes"] is True
    assert res["changes"][0]["path"] == "$[]"


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        diff_json_schemas("bad", {})  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-schema-mig-diff"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("evaluate_contract_gate", {"old_schema": OLD_SCHEMA, "new_schema": OLD_SCHEMA})
    assert out["decision"] == "pass"

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
