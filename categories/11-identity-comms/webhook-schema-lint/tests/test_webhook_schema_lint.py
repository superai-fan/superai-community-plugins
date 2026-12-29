"""Tests for webhook-schema-lint plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import webhook_schema_lint as mod


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-webhook-schema-lint"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_validate_envelope_clean_and_sensitive_key() -> None:
    good = {
        "event_id": "evt_123456",
        "type": "order.paid",
        "timestamp": "2026-12-26T10:00:00Z",
        "version": "1.0",
        "idempotency_key": "idem_abc",
        "data": {"order_id": "ord_1", "amount": 42},
    }
    assert mod.validate_envelope(good)["verdict"] == "pass"

    bad = dict(good)
    bad["type"] = "BadType"
    bad["timestamp"] = "not-a-time"
    bad["data"] = {"nested": {"password": "redacted"}}
    res = mod.validate_envelope(bad)
    assert res["valid"] is False
    codes = {i["code"] for i in res["issues"]}
    assert "INVALID_EVENT_TYPE" in codes
    assert "INVALID_TIMESTAMP" in codes
    assert "SENSITIVE_PAYLOAD_KEY" in codes


def test_lint_event_catalog_duplicates_and_version_drift() -> None:
    events = [
        {"event_id": "evt_dup_1", "type": "user.created", "timestamp": "2026-12-26T10:00:00Z", "version": "1.0", "idempotency_key": "k1", "data": {}},
        {"event_id": "evt_dup_1", "type": "user.updated", "timestamp": "2026-12-26T10:01:00Z", "version": "2", "idempotency_key": "k2", "data": {}},
    ]
    res = mod.lint_event_catalog(events)
    assert res["clean"] is False
    assert res["duplicate_ids"] == ["evt_dup_1"]
    assert len(res["version_styles"]) == 2


def test_validate_payload_schema_pass_and_errors() -> None:
    schema = {
        "type": "object",
        "required": ["order_id", "amount"],
        "additionalProperties": False,
        "properties": {
            "order_id": {"type": "string", "minLength": 3},
            "amount": {"type": "number", "minimum": 0},
            "status": {"type": "string", "enum": ["paid", "refunded"]},
        },
    }
    assert mod.validate_payload_schema({"order_id": "o123", "amount": 9.9, "status": "paid"}, schema)["valid"] is True
    bad = mod.validate_payload_schema({"order_id": "o1", "status": "draft", "extra": 1}, schema)
    assert bad["valid"] is False
    assert bad["error_count"] >= 3


def test_diff_schema_versions_breaking_and_non_breaking() -> None:
    base = {
        "required": ["id"],
        "properties": {
            "id": {"type": "string"},
            "status": {"type": "string", "enum": ["open", "closed"]},
            "legacy": {"type": "string"},
        },
    }
    target = {
        "required": ["id", "currency"],
        "properties": {
            "id": {"type": "integer"},
            "status": {"type": "string", "enum": ["open"]},
            "currency": {"type": "string"},
            "note": {"type": "string"},
        },
    }
    diff = mod.diff_schema_versions(base, target)
    assert diff["is_breaking"] is True
    assert diff["recommended_bump"] == "major"
    codes = {b["code"] for b in diff["breaking_changes"]}
    assert {"FIELD_REMOVED", "TYPE_CHANGED", "ENUM_SHRUNK", "REQUIRED_FIELD_ADDED"} <= codes


def test_diff_schema_minor_bump() -> None:
    base = {"properties": {"id": {"type": "string"}}}
    target = {"properties": {"id": {"type": "string"}, "tag": {"type": "string"}}}
    diff = mod.diff_schema_versions(base, target)
    assert diff["is_breaking"] is False
    assert diff["recommended_bump"] == "minor"


def test_generate_sample_envelope_validates() -> None:
    schema = {
        "type": "object",
        "properties": {
            "user_id": {"type": "string"},
            "plan": {"type": "string", "enum": ["pro", "team"]},
            "seats": {"type": "integer", "minimum": 5},
        },
    }
    out = mod.generate_sample_envelope("billing.upgraded", data_schema=schema)
    assert out["validation"]["valid"] is True
    assert out["envelope"]["data"]["plan"] == "pro"
    assert out["envelope"]["data"]["seats"] == 5


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("generate_sample_envelope", {"event_type": ""})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"event_type": "order.created"})
    assert mod.main(["--tool", "generate_sample_envelope", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["envelope"]["type"] == "order.created"
