"""Unit tests for prompt-json-diff."""

from __future__ import annotations

import pytest

from src.prompt_json_diff import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_parser_compatibility,
    diff_output_schemas,
    generate_migration_notes,
    handle_tool_call,
    measure_prompt_complexity,
)


V1 = {
    "type": "object",
    "additionalProperties": False,
    "required": ["status", "score"],
    "properties": {
        "status": {"type": "string", "enum": ["ok", "warn", "fail"]},
        "score": {"type": "number", "maximum": 1.0},
        "legacy": {"type": "string"},
    },
}

V2_BREAKING = {
    "type": "object",
    "required": ["status", "score", "reason"],
    "properties": {
        "status": {"type": "string", "enum": ["ok", "fail"]},
        "score": {"type": "integer", "maximum": 0.9},
        "reason": {"type": "string"},
    },
}

V2_ADDITIVE = {
    "type": "object",
    "required": ["status", "score"],
    "properties": {
        "status": {"type": "string", "enum": ["ok", "warn", "fail"]},
        "score": {"type": "number", "maximum": 1.0},
        "legacy": {"type": "string"},
        "extra_note": {"type": "string"},
    },
}


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-prompt-json-diff"
    assert len(TOOL_SPEC) == 4


def test_measure_prompt_complexity() -> None:
    res = measure_prompt_complexity(V1)
    assert res["field_count"] == 3
    assert res["required_count"] == 2
    assert res["estimated_tokens"] > 10


def test_diff_output_schemas_breaking() -> None:
    res = diff_output_schemas(V1, V2_BREAKING)
    assert res["semver_bump"] == "major"
    kinds = {b["kind"] for b in res["breaking_changes"]}
    assert {"field_removed", "new_required_field", "type_changed", "enum_values_removed", "constraint_tightened"} <= kinds


def test_diff_output_schemas_minor_and_patch() -> None:
    assert diff_output_schemas(V1, V2_ADDITIVE)["semver_bump"] == "minor"
    assert diff_output_schemas(V1, V1)["semver_bump"] == "patch"


def test_check_parser_compatibility_strict_additional() -> None:
    res = check_parser_compatibility(V1, V2_ADDITIVE)
    assert res["backward_compatible"] is False
    assert "v1_forbids_additional_properties" in res["parser_risks"]


def test_generate_migration_notes() -> None:
    res = generate_migration_notes(V1, V2_BREAKING)
    assert "MAJOR" in res["markdown"]
    assert "Breaking Changes" in res["markdown"]


def test_invalid_schema_raises() -> None:
    with pytest.raises(ValueError, match="JSON objects"):
        diff_output_schemas([], V1)  # type: ignore[arg-type]


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("diff_output_schemas", {"schema_v1": V1, "schema_v2": V2_ADDITIVE})
    assert res["plugin_id"] == PLUGIN_ID
    assert res["semver_bump"] == "minor"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
