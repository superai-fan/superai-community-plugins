"""Tests for json-fixture-gen plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import json_fixture_gen as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}

_USER_SCHEMA = {
    "type": "object",
    "required": ["name", "age"],
    "additionalProperties": False,
    "properties": {
        "name": {"type": "string", "minLength": 2, "maxLength": 10},
        "age": {"type": "integer", "minimum": 18, "maximum": 120},
        "email": {"type": "string", "format": "email"},
        "role": {"type": "string", "enum": ["viewer", "editor", "admin"]},
    },
}


def test_manifest_strict_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-json-fixture-gen"
    assert manifest["category"] == "开发与运行时"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["license"] == "MIT"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_generate_valid_is_reproducible_and_passes_validator() -> None:
    r1 = mod.handle_tool("generate_valid", {"schema": _USER_SCHEMA, "count": 3, "seed": 7})
    r2 = mod.handle_tool("generate_valid", {"schema": _USER_SCHEMA, "count": 3, "seed": 7})
    assert r1["ok"] is True
    assert r1["plugin_id"] == mod.PLUGIN_ID
    assert r1["result"]["instances"] == r2["result"]["instances"]
    for inst in r1["result"]["instances"]:
        assert mod.validate_instance(_USER_SCHEMA, inst)["valid"] is True


def test_generate_minimal_only_required_keys() -> None:
    out = mod.handle_tool("generate_minimal", {"schema": _USER_SCHEMA, "seed": 1})
    assert out["ok"] is True
    inst = out["result"]["instance"]
    assert set(inst.keys()) == {"name", "age"}
    assert mod.validate_instance(_USER_SCHEMA, inst)["valid"] is True


def test_generate_boundaries_exact_limits() -> None:
    out = mod.handle_tool("generate_boundaries", {"schema": _USER_SCHEMA})
    assert out["ok"] is True
    lo = out["result"]["min_boundary"]
    hi = out["result"]["max_boundary"]
    assert len(lo["name"]) == 2 and lo["age"] == 18 and lo["role"] == "viewer"
    assert len(hi["name"]) == 10 and hi["age"] == 120 and hi["role"] == "admin"


def test_generate_negatives_all_fail_validation() -> None:
    out = mod.handle_tool("generate_negatives", {"schema": _USER_SCHEMA, "seed": 3})
    assert out["ok"] is True
    assert out["result"]["count"] >= 6
    for case in out["result"]["cases"]:
        assert mod.validate_instance(_USER_SCHEMA, case["payload"])["valid"] is False


def test_local_ref_support() -> None:
    schema = {
        "type": "object",
        "required": ["tag"],
        "properties": {"tag": {"$ref": "#/$defs/Tag"}},
        "$defs": {"Tag": {"type": "string", "enum": ["alpha", "beta"]}},
    }
    inst = mod.generate_minimal(schema)["instance"]
    assert inst["tag"] in ("alpha", "beta")
    assert mod.validate_instance(schema, inst)["valid"] is True


def test_error_handling_invalid_inputs() -> None:
    assert mod.handle_tool("generate_valid", {"schema": "bad"})["ok"] is False
    assert mod.handle_tool("generate_valid", {"schema": _USER_SCHEMA, "count": 0})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    args = json.dumps({"schema": {"type": "object", "required": ["ok"], "properties": {"ok": {"type": "boolean"}}}})
    assert mod.main(["--tool", "generate_minimal", "--args", args]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert isinstance(ran["result"]["instance"]["ok"], bool)
