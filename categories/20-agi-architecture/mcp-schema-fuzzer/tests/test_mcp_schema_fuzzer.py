"""Unit tests for mcp-schema-fuzzer plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_token_bloat,
    audit_tool_specs,
    generate_boundary_cases,
    handle_tool_call,
    validate_payload,
)
from src.mcp_schema_fuzzer import main


def _good_tool() -> dict:
    return {
        "name": "query_records",
        "description": "Search indexed records with deterministic filtering and limit controls.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "minLength": 2, "description": "Non-empty query text."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 10, "description": "Maximum rows."},
                "mode": {"type": "string", "enum": ["fast", "exact"], "description": "Lookup strategy."},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    }


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-mcp-schema-fuzzer"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_tool_specs",
        "generate_boundary_cases",
        "validate_payload",
        "analyze_token_bloat",
    }


def test_audit_good_tool_passes():
    res = audit_tool_specs([_good_tool()])
    assert res["all_passed"] is True
    assert res["total_errors"] == 0
    assert res["reports"][0]["depth"] == 2


def test_audit_flags_defects_and_ambiguity():
    bad = {
        "name": "1bad",
        "description": "Do stuff etc.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "count": {"type": "integer", "minimum": 10, "maximum": 2, "description": "Maybe any value."},
                "flag": {"type": "boolean", "enum": ["yes", "no"]},
            },
            "required": ["missing_field"],
        },
    }
    res = audit_tool_specs([bad, {"name": "1bad", "description": "dup", "inputSchema": {"type": "array"}}])
    assert res["all_passed"] is False
    codes = {i["code"] for r in res["reports"] for i in r["issues"]}
    assert "INVALID_TOOL_NAME" in codes
    assert "DUPLICATE_TOOL_NAME" in codes
    assert "REQUIRED_NOT_DEFINED" in codes
    assert "IMPOSSIBLE_NUMERIC_BOUNDS" in codes
    assert "ENUM_TYPE_MISMATCH" in codes
    assert "AMBIGUOUS_DESCRIPTION" in codes


def test_generate_boundary_cases_roundtrip_validation():
    tool = _good_tool()
    gen = generate_boundary_cases(tool, include_negative=True)
    assert gen["positive_count"] == 3
    assert gen["negative_count"] >= 4
    for case in gen["cases"]:
        check = validate_payload(tool["inputSchema"], case["payload"])
        assert check["valid"] is case["expect_valid"], f"Failed case {case['id']}: {check['errors']}"


def test_generate_boundary_cases_positive_only():
    gen = generate_boundary_cases(_good_tool(), include_negative=False)
    assert gen["negative_count"] == 0
    assert gen["case_count"] == 3


def test_validate_payload_additional_properties():
    schema = _good_tool()["inputSchema"]
    bad = validate_payload(schema, {"query": "ok", "extra": 1})
    assert bad["valid"] is False
    assert any("unexpected field" in e for e in bad["errors"])


def test_analyze_token_bloat_detects_overage():
    verbose = {
        "name": "verbose_tool",
        "description": "Long description " * 30,
        "inputSchema": {
            "type": "object",
            "properties": {f"p{i}": {"type": "string", "description": "d" * 140} for i in range(12)},
        },
    }
    res = analyze_token_bloat([verbose, _good_tool()], budget_tokens=200, max_desc_chars=150)
    assert res["within_budget"] is False
    assert res["overage_tokens"] > 0
    assert res["tools"][0]["name"] == "verbose_tool"
    assert len(res["tools"][0]["compaction_tips"]) >= 2


def test_handle_tool_call_and_errors():
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown", {})
    with pytest.raises(ValueError, match="non-empty"):
        audit_tool_specs([])
    res = handle_tool_call("audit_tool_specs", {"tools": [_good_tool()]})
    assert res["all_passed"] is True


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"tool": _good_tool()})
    assert main(["--tool", "generate_boundary_cases", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["case_count"] >= 7
