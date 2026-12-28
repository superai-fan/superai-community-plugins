"""Unit tests for prompt-json-schema."""

from __future__ import annotations

import pytest

from src.prompt_json_schema import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_contract_alignment,
    check_enum_parity,
    extract_schema_contract,
    generate_contract_clause,
    handle_tool_call,
)


SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["verdict", "confidence"],
    "properties": {
        "verdict": {"type": "string", "enum": ["pass", "warn", "fail"]},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        "notes": {"type": "string"},
    },
}

ALIGNED_PROMPT = (
    'Return ONLY JSON with keys: "verdict" (pass, warn, fail), '
    '"confidence" (0 to 1), and optional "notes".'
)

DRIFT_PROMPT = 'Return JSON with {"status": "ok", "confidence": 0.5, "extra_field": true}.'


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-prompt-json-schema"
    assert len(TOOL_SPEC) == 4


def test_extract_schema_contract_nested() -> None:
    nested = {
        "type": "object",
        "required": ["items"],
        "properties": {
            "items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["id"],
                    "properties": {"id": {"type": "string"}},
                },
            }
        },
    }
    res = extract_schema_contract(nested)
    assert res["field_count"] == 2
    assert "items[].id" in res["required_fields"]


def test_audit_contract_alignment_aligned() -> None:
    res = audit_contract_alignment(ALIGNED_PROMPT, SCHEMA)
    assert res["verdict"] == "aligned"
    assert res["alignment_score"] >= 95.0
    assert res["missing_required_fields"] == []
    assert res["phantom_prompt_keys"] == []


def test_audit_contract_alignment_detects_drift() -> None:
    res = audit_contract_alignment(DRIFT_PROMPT, SCHEMA)
    assert res["verdict"] == "mismatch"
    assert "verdict" in res["missing_required_fields"]
    assert "status" in res["phantom_prompt_keys"]
    assert "extra_field" in res["phantom_prompt_keys"]
    assert res["additional_properties_note"] != ""


def test_check_enum_parity() -> None:
    res = check_enum_parity('Choose verdict from pass or warn.', SCHEMA)
    assert res["parity_ok"] is False
    assert res["missing_enum_values"]["verdict"] == ["fail"]


def test_generate_contract_clause_en_and_zh() -> None:
    en = generate_contract_clause(SCHEMA, language="en")
    zh = generate_contract_clause(SCHEMA, language="zh")
    assert "`verdict`" in en["clause"]
    assert "必填" in zh["clause"]
    assert "可选" in zh["clause"]


def test_invalid_schema_raises() -> None:
    with pytest.raises(ValueError, match="JSON object"):
        extract_schema_contract(["not", "a", "dict"])  # type: ignore[arg-type]


def test_handle_tool_call_dispatch_and_unknown() -> None:
    res = handle_tool_call("audit_contract_alignment", {"prompt": ALIGNED_PROMPT, "schema": SCHEMA})
    assert res["plugin_id"] == PLUGIN_ID
    assert res["verdict"] == "aligned"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
