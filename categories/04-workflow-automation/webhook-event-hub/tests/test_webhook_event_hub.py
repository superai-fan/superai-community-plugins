"""Tests for webhook-event-hub plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import webhook_event_hub as mod  # noqa: E402


def test_manifest_schema() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == "superai-webhook-event-hub"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_verify_hmac_valid_and_invalid() -> None:
    body = '{"event":"ping"}'
    key = "unit-test-hmac-key"
    ts = 1700000000
    sig = mod.compute_signature(body, key, timestamp=ts)

    ok = mod.handle_tool(
        "verify_webhook",
        {"payload": body, "signature": sig, "signing_key": key, "timestamp": ts, "now_ts": ts + 10},
    )
    assert ok["ok"] is True
    assert ok["result"]["valid"] is True

    bad_sig = mod.handle_tool(
        "verify_webhook",
        {"payload": body, "signature": "sha256=deadbeef", "signing_key": key, "timestamp": ts, "now_ts": ts + 10},
    )
    assert bad_sig["result"]["valid"] is False
    assert bad_sig["result"]["reason"] == "signature_mismatch"

    stale = mod.handle_tool(
        "verify_webhook",
        {"payload": body, "signature": sig, "signing_key": key, "timestamp": ts, "now_ts": ts + 999, "tolerance_seconds": 300},
    )
    assert stale["result"]["valid"] is False
    assert stale["result"]["reason"] == "timestamp_out_of_window"


def test_topic_routing_wildcards() -> None:
    routes = [
        {"pattern": "order.*", "target": "orders_service", "mapping": {"order_id": "$.data.id"}},
        {"pattern": "billing.#", "target": "billing_audit"},
    ]
    r1 = mod.handle_tool("route_event", {"topic": "order.created", "routes": routes, "payload": {"data": {"id": "O-42"}}})
    assert r1["ok"] is True
    assert r1["result"]["matched_count"] == 1
    assert r1["result"]["deliveries"][0]["payload"] == {"order_id": "O-42"}

    r2 = mod.handle_tool("route_event", {"topic": "billing.eu.invoice.paid", "routes": routes})
    assert r2["result"]["matched_count"] == 1
    assert r2["result"]["deliveries"][0]["target"] == "billing_audit"

    r3 = mod.handle_tool("route_event", {"topic": "unknown.topic", "routes": routes})
    assert r3["result"]["should_dlq"] is True


def test_transform_payload_nested_and_default() -> None:
    payload = {"meta": {"items": [{"sku": "A1"}, {"sku": "B2"}]}}
    res = mod.handle_tool(
        "transform_payload",
        {
            "payload": payload,
            "mapping": {
                "second_sku": "meta.items.1.sku",
                "region": {"path": "meta.region", "default": "global"},
                "missing": "meta.nope",
            },
        },
    )
    assert res["ok"] is True
    assert res["result"]["transformed"] == {"second_sku": "B2", "region": "global"}
    assert res["result"]["missing_paths"] == ["meta.nope"]


def test_manage_dlq_lifecycle() -> None:
    enq = mod.handle_tool("manage_dlq", {"action": "enqueue", "queue": [], "event": {"topic": "x"}, "reason": "no_route"})
    assert enq["ok"] is True
    assert enq["result"]["count"] == 1

    popped = mod.handle_tool("manage_dlq", {"action": "pop_retry", "queue": enq["result"]["queue"], "max_items": 1})
    assert len(popped["result"]["retried"]) == 1
    assert popped["result"]["remaining_count"] == 0

    purged = mod.handle_tool("manage_dlq", {"action": "purge", "queue": enq["result"]["queue"]})
    assert purged["result"]["purged_count"] == 1
    assert purged["result"]["queue"] == []


def test_pluggable_dispatcher_callback() -> None:
    seen: list[tuple[str, dict]] = []
    res = mod.route_webhook_event(
        "user.signup",
        [{"pattern": "user.*", "target": "welcome"}],
        {"id": 9},
        dispatcher=lambda tgt, body: (seen.append((tgt, body)) or "accepted"),
    )
    assert res["deliveries"][0]["callback_result"] == "accepted"
    assert seen == [("welcome", {"id": 9})]


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert mod.main(["--tool", "manage_dlq", "--args", '{"action": "bad"}']) == 1
