"""Tests for webhook-spec-gen plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import webhook_spec_gen as mod


def _events() -> list[dict]:
    return [
        {
            "name": "invoice.paid",
            "summary": "Triggered when an invoice settles.",
            "fields": {
                "invoice_id": {"type": "string", "required": True},
                "amount_cents": {"type": "integer", "required": True, "example": 2500},
                "contact_email": {"type": "string", "required": False},
            },
        },
        {
            "name": "account.plan_changed",
            "summary": "Triggered on subscription tier change.",
            "fields": {
                "tier": {"type": "string", "required": True, "enum": ["free", "pro", "enterprise"]},
            },
        },
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-webhook-spec-gen"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert len({t.lower() for t in manifest["intent_tags"]}) == len(manifest["intent_tags"])


def test_build_and_validate_spec() -> None:
    built = mod.build_webhook_spec("billing", _events())
    assert built["valid"] is True
    assert built["spec"]["event_count"] == 2
    val = mod.validate_webhook_spec(built["spec"])
    assert val["error_count"] == 0


def test_validate_catches_bad_contract() -> None:
    bad = {
        "info": {"service": "demo"},
        "headers": {},
        "retry": {"max_attempts": 99, "timeout_seconds": 120, "initial_delay_seconds": 10, "max_delay_seconds": 5},
        "events": {"BadName": {"fields": {"x": {"type": "bogus"}}}},
    }
    val = mod.validate_webhook_spec(bad)
    codes = {i["code"] for i in val["issues"]}
    assert "missing_signature_header" in codes
    assert "invalid_max_attempts" in codes
    assert "invalid_backoff_window" in codes
    assert "invalid_event_name" in codes
    assert "invalid_field_type" in codes


def test_generate_sample_payload() -> None:
    spec = mod.build_webhook_spec("billing", _events())["spec"]
    sample = mod.generate_sample_payload(spec, "invoice.paid", delivery_id="evt_1", timestamp=1700000000)
    assert sample["payload"]["event"] == "invoice.paid"
    assert sample["payload"]["data"]["amount_cents"] == 2500
    assert sample["payload"]["data"]["contact_email"] == "user@example.com"
    assert "X-Webhook-Signature" in sample["headers"]


def test_diff_webhook_specs_breaking_and_non_breaking() -> None:
    old_spec = mod.build_webhook_spec("billing", _events())["spec"]
    updated_events = [
        {
            "name": "invoice.paid",
            "fields": {
                "invoice_id": {"type": "integer", "required": True},
                "note": {"type": "string", "required": False},
            },
        },
        {"name": "invoice.refunded", "fields": {"refund_id": {"type": "string", "required": True}}},
    ]
    new_spec = mod.build_webhook_spec("billing", updated_events, version="2.0.0")["spec"]
    diff = mod.diff_webhook_specs(old_spec, new_spec)
    assert diff["has_breaking_changes"] is True
    kinds = {c["kind"] for c in diff["breaking_changes"]}
    assert {"event_removed", "field_removed", "field_type_changed"}.issubset(kinds)
    assert diff["non_breaking_count"] == 2


def test_render_spec_markdown() -> None:
    spec = mod.build_webhook_spec("billing", _events())["spec"]
    md = mod.render_spec_markdown(spec, title="Billing Webhooks")
    assert "# Billing Webhooks" in md["content"]
    assert "`invoice.paid`" in md["content"]
    assert "`X-Webhook-Signature`" in md["content"]


def test_validation_errors() -> None:
    assert mod.handle_tool("build_webhook_spec", {"service": "", "events": _events()})["ok"] is False
    assert mod.handle_tool("generate_sample_payload", {"spec": {"events": {}}, "event_name": "x.y"})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "build_webhook_spec", "--args", json.dumps({"service": "billing", "events": _events()})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["valid"] is True
