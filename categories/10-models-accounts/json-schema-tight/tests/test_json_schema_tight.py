"""Tests for json-schema-tight plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import json_schema_tight as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-json-schema-tight"
    assert manifest["slug"] == "json-schema-tight"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/json-schema-tight"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_tighten_schema_enforces_strict_mode() -> None:
    loose = {
        "type": "object",
        "properties": {
            "id": {"type": "string"},
            "note": {"type": "string"},
            "meta": {"type": "object", "properties": {"tag": {"type": "string"}}},
        },
        "required": ["id"],
        "patternProperties": {"^x-": {"type": "string"}},
    }
    res = mod.tighten_schema(loose)
    assert res["strict_ready"] is True
    s = res["strict_schema"]
    assert s["additionalProperties"] is False
    assert set(s["required"]) == {"id", "note", "meta"}
    assert s["properties"]["note"]["type"] == ["string", "null"]
    assert "patternProperties" not in s
    assert s["properties"]["meta"]["additionalProperties"] is False


def test_check_strict_ready_reports_issues() -> None:
    bad = {"type": "object", "properties": {"a": {"type": "integer"}}, "oneOf": [{"type": "object"}]}
    chk = mod.check_strict_ready(bad)
    assert chk["strict_ready"] is False
    codes = {i["code"] for i in chk["issues"]}
    assert "unsupported_keyword" in codes
    assert "missing_additional_properties_false" in codes
    assert "incomplete_required" in codes


def test_audit_complexity_flags_limits() -> None:
    deep = {"type": "object", "properties": {"a": {"type": "object", "properties": {"b": {"type": "object", "properties": {"c": {"type": "string", "enum": ["1", "2", "3"]}}}}}}}
    res = mod.audit_complexity(deep, max_depth=3, max_enum_values=2)
    assert res["within_limits"] is False
    assert res["stats"]["max_depth"] == 4
    assert res["stats"]["total_enum_values"] == 3


def test_normalize_schema_strips_metadata() -> None:
    raw = {
        "$schema": "https://example.com/draft",
        "$id": "demo",
        "type": "object",
        "description": "Root doc",
        "required": ["b", "a", "a"],
        "properties": {"b": {"type": "string"}, "a": {"type": "integer"}},
    }
    norm = mod.normalize_schema(raw, keep_descriptions=False)["normalized_schema"]
    assert "$schema" not in norm
    assert "$id" not in norm
    assert "description" not in norm
    assert norm["required"] == ["a", "b"]


def test_generate_sample_respects_constraints() -> None:
    schema = {
        "type": "object",
        "properties": {
            "status": {"type": "string", "enum": ["active", "paused"]},
            "count": {"type": "integer", "minimum": 3},
            "code": {"type": "string", "minLength": 8},
            "tags": {"type": "array", "items": {"type": "string"}, "minItems": 2},
        },
    }
    out = mod.generate_sample(schema)
    s = out["sample"]
    assert s["status"] == "active"
    assert s["count"] == 3
    assert len(s["code"]) >= 8
    assert len(s["tags"]) == 2


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("check_strict_ready", {"schema": {"type": "object", "properties": {}, "required": [], "additionalProperties": False}})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["result"]["strict_ready"] is True

    assert mod.handle_tool("tighten_schema", {"schema": "not-a-dict"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"schema": {"type": "object", "properties": {"x": {"type": "integer"}}}})
    assert mod.main(["--tool", "tighten_schema", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["strict_ready"] is True
