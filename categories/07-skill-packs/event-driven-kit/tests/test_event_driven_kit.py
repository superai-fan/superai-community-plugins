"""Tests for event-driven-kit."""

from __future__ import annotations

import json
import pathlib

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_manifest_and_skill_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-event-driven-kit"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len(tags) == len({t.strip().lower() for t in tags})
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---") and "name: event-driven-kit" in skill
    assert len(TOOL_SPEC) == 5


def test_audit_event_schemas() -> None:
    good = handle_tool("audit_event_schemas", {
        "events": [{
            "name": "order.created",
            "envelope_fields": ["event_id", "event_type", "schema_version", "occurred_at", "source"],
            "compatibility": "backward",
            "max_payload_kb": 12,
        }]
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_event_schemas", {
        "events": [{
            "name": "doc.uploaded",
            "envelope_fields": ["event_id"],
            "compatibility": "none",
            "max_payload_kb": 512,
            "embeds_binary_blobs": True,
        }]
    })
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 2


def test_audit_consumer_resilience() -> None:
    good = handle_tool("audit_consumer_resilience", {
        "consumers": [{
            "name": "invoice-worker",
            "idempotent": True,
            "dlq_configured": True,
            "dlq_owner": "billing",
            "dlq_alerted": True,
            "max_retries": 5,
            "exponential_backoff": True,
        }]
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"

    bad = handle_tool("audit_consumer_resilience", {
        "consumers": [{
            "name": "fragile-worker",
            "idempotent": False,
            "dlq_configured": False,
            "max_retries": 50,
            "exponential_backoff": False,
        }]
    })
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 3


def test_evaluate_ordering_backpressure() -> None:
    res = handle_tool("evaluate_ordering_backpressure", {
        "streams": [{
            "name": "ledger-entries",
            "requires_ordering": True,
            "partition_key": "",
            "prefetch_limit": 0,
            "backpressure_mode": "none",
            "lag_alert_threshold": 0,
        }]
    })
    assert res["ok"] is True and res["result"]["status"] == "BLOCKED"

    ok = handle_tool("evaluate_ordering_backpressure", {
        "streams": [{
            "name": "ledger-entries",
            "requires_ordering": True,
            "partition_key": "account_id",
            "prefetch_limit": 64,
            "backpressure_mode": "bounded_queue",
            "lag_alert_threshold": 5000,
            "peak_events_per_sec": 200,
        }]
    })
    assert ok["ok"] is True and ok["result"]["status"] == "READY"


def test_check_outbox_and_replay() -> None:
    bad = handle_tool("check_outbox_and_replay", {
        "topics": [{"name": "payments", "transactional_outbox": False, "retention_days": 2, "replay_safe": False, "offset_checkpointing": False}],
        "min_retention_days": 7,
    })
    assert bad["ok"] is True and bad["result"]["status"] == "BLOCKED"
    assert len(bad["result"]["blockers"]) == 2

    good = handle_tool("check_outbox_and_replay", {
        "topics": [{"name": "payments", "transactional_outbox": True, "retention_days": 14, "replay_safe": True, "offset_checkpointing": True}],
        "min_retention_days": 7,
    })
    assert good["ok"] is True and good["result"]["status"] == "READY"


def test_render_eda_review() -> None:
    rep = handle_tool("render_eda_review", {
        "system_name": "checkout-bus",
        "events": [{"name": "cart.checked_out", "envelope_fields": ["event_id", "event_type", "schema_version", "occurred_at", "source"], "compatibility": "full", "max_payload_kb": 8}],
        "consumers": [{"name": "fulfill", "idempotent": True, "dlq_configured": True, "dlq_owner": "ops", "max_retries": 4, "exponential_backoff": True}],
        "streams": [{"name": "orders", "requires_ordering": True, "partition_key": "order_id", "prefetch_limit": 32, "backpressure_mode": "pause_resume", "lag_alert_threshold": 1000, "peak_events_per_sec": 100}],
        "topics": [{"name": "orders", "transactional_outbox": True, "retention_days": 14, "replay_safe": True, "offset_checkpointing": True}],
    })
    assert rep["ok"] is True
    assert rep["result"]["gate_status"] == "READY"
    assert "Overall Gate: READY" in rep["result"]["markdown"]


def test_error_handling() -> None:
    assert handle_tool("unknown_tool", {})["ok"] is False
    assert handle_tool("audit_event_schemas", {"events": []})["ok"] is False
    assert handle_tool("audit_consumer_resilience", {"consumers": []})["ok"] is False


def test_cli_entrypoints(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    args = json.dumps({"topics": [{"name": "t1", "transactional_outbox": True, "retention_days": 10, "replay_safe": True}]})
    assert main(["--tool", "check_outbox_and_replay", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["result"]["status"] == "READY"
    assert main(["--tool", "check_outbox_and_replay", "--args", "{bad"]) == 2
