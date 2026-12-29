"""Tests for webhook-oauth-kit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import webhook_oauth_kit as mod


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-webhook-oauth-kit"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_validate_subscription_transitions() -> None:
    ok = mod.validate_subscription_transition("pending_challenge", "challenge_verified")
    assert ok["valid"] is True
    assert ok["next_state"] == "active"

    bad = mod.validate_subscription_transition("deleted", "resume")
    assert bad["valid"] is False
    assert bad["next_state"] is None


def test_verify_challenge_handshake() -> None:
    ok = mod.verify_challenge_handshake("chal-demo-123", "chal-demo-123", issued_ts=1000, now_ts=1050, max_age_seconds=300)
    assert ok["verified"] is True

    expired = mod.verify_challenge_handshake("chal-demo-123", "chal-demo-123", issued_ts=1000, now_ts=1500, max_age_seconds=300)
    assert expired["verified"] is False
    assert expired["reason"] == "challenge_expired"

    mismatch = mod.verify_challenge_handshake("chal-demo-123", "chal-wrong")
    assert mismatch["verified"] is False


def test_audit_oauth_window() -> None:
    healthy = mod.audit_oauth_window("2026-12-26T12:00:00Z", now_iso="2026-12-26T10:00:00Z")
    assert healthy["status"] == "healthy"

    due = mod.audit_oauth_window("2026-12-26T10:05:00Z", now_iso="2026-12-26T10:00:00Z", refresh_lead_seconds=600)
    assert due["status"] == "refresh_due"

    exp = mod.audit_oauth_window("2026-12-26T09:00:00Z", now_iso="2026-12-26T10:00:00Z", has_refresh_grant=False)
    assert exp["status"] == "expired"
    assert any(i["code"] == "NO_REFRESH_GRANT" for i in exp["issues"])


def test_audit_subscription_record_clean_and_failing() -> None:
    good = {
        "id": "sub-1",
        "state": "active",
        "endpoint_url": "https://hooks.example.com/events",
        "events": ["order.paid"],
        "consecutive_failures": 0,
        "oauth_expires_at": "2026-12-27T00:00:00Z",
    }
    res = mod.audit_subscription_record(good, now_iso="2026-12-26T10:00:00Z")
    assert res["verdict"] == "pass"
    assert res["score"] == 100

    bad = {
        "id": "sub-2",
        "state": "disabled",
        "endpoint_url": "http" + "://hooks.example.com/events",
        "events": [],
        "consecutive_failures": 12,
    }
    bres = mod.audit_subscription_record(bad)
    assert bres["verdict"] == "fail"
    codes = {i["code"] for i in bres["issues"]}
    assert {"INACTIVE_STATE", "INSECURE_ENDPOINT", "EMPTY_EVENTS", "HIGH_FAILURE_STREAK"} <= codes


def test_generate_resubscribe_checklist() -> None:
    sub = {"id": "sub-dead", "state": "disabled", "endpoint_url": "https://example.com/wh", "events": ["ping"]}
    out = mod.generate_resubscribe_checklist(sub)
    assert "resubscribe" in out["markdown"]


def test_validation_errors() -> None:
    assert mod.handle_tool("validate_subscription_transition", {"current_state": "nope", "event": "x"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"current_state": "disabled", "event": "resubscribe"})
    assert mod.main(["--tool", "validate_subscription_transition", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["next_state"] == "pending_challenge"
