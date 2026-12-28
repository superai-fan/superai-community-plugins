"""Tests for event-schema-evolve plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import event_schema_evolve as mod


def _v1() -> dict:
    return {
        "type": "object",
        "properties": {
            "id": {"type": "string"},
            "amount": {"type": "integer"},
            "status": {"type": "string", "enum": ["open", "closed"]},
        },
        "required": ["id", "amount"],
    }


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-event-schema-evolve"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_diff_schemas_detects_changes() -> None:
    v2 = _v1()
    v2["properties"]["note"] = {"type": "string"}
    v2["properties"]["amount"] = {"type": "number"}
    diff = mod.diff_schemas(_v1(), v2)
    assert diff["identical"] is False
    changes = {c["change"] for c in diff["changes"]}
    assert {"field_added", "type_changed"}.issubset(changes)


def test_check_compatibility_backward_and_full() -> None:
    v2_safe = _v1()
    v2_safe["properties"]["note"] = {"type": "string"}
    assert mod.check_compatibility(_v1(), v2_safe, mode="full")["compatible"] is True

    v2_break = _v1()
    v2_break["properties"]["tenant"] = {"type": "string"}
    v2_break["required"].append("tenant")
    assert mod.check_compatibility(_v1(), v2_break, mode="backward")["compatible"] is False
    # Forward compatible because old readers ignore extra 'tenant'.
    assert mod.check_compatibility(_v1(), v2_break, mode="forward")["compatible"] is True


def test_check_compatibility_int_to_number_and_enum_removal() -> None:
    v2_widen = _v1()
    v2_widen["properties"]["amount"] = {"type": "number"}
    assert mod.check_compatibility(_v1(), v2_widen, mode="backward")["compatible"] is True
    assert mod.check_compatibility(_v1(), v2_widen, mode="forward")["compatible"] is False

    v2_enum = _v1()
    v2_enum["properties"]["status"]["enum"] = ["open"]
    assert mod.check_compatibility(_v1(), v2_enum, mode="backward")["compatible"] is False


def test_check_evolution_chain_transitive() -> None:
    v1 = _v1()
    v2 = _v1()
    v2["properties"]["amount"] = {"type": "number"}
    v3 = _v1()
    v3["properties"]["amount"] = {"type": "string"}
    chain = mod.check_evolution_chain([v1, v2, v3], mode="backward_transitive")
    assert chain["compatible"] is False
    assert chain["transitions"][0]["compatible"] is True
    assert chain["transitions"][1]["compatible"] is False


def test_suggest_migration() -> None:
    v2 = _v1()
    v2["properties"]["amount"] = {"type": "string"}
    v2["properties"]["owner"] = {"type": "string"}
    v2["required"].append("owner")
    mig = mod.suggest_migration(_v1(), v2, mode="backward")
    assert mig["compatible_as_is"] is False
    strategies = {s["strategy"] for s in mig["migration_steps"]}
    assert "dual_field_expand_contract" in strategies
    assert "add_optional_with_default_first" in strategies


def test_validate_event_payload() -> None:
    ok = mod.validate_event_payload(_v1(), {"id": "e1", "amount": 10, "status": "open"})
    assert ok["valid"] is True

    bad = mod.validate_event_payload(_v1(), {"id": 123, "status": "invalid"})
    assert bad["valid"] is False
    assert bad["error_count"] >= 3


def test_cli_and_error_handling(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("check_evolution_chain", {"schemas": [_v1()]})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"schema": _v1(), "payload": {"id": "a", "amount": 1}})
    assert mod.main(["--tool", "validate_event_payload", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["valid"] is True

    assert mod.main(["--tool", "diff_schemas", "--args", "{bad"]) == 2
