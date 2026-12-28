"""Tests for event-bus-router plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import event_bus_router as mod


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-event-bus-router"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["zero_trust_verified"] is True


def test_match_topic_amqp_and_mqtt() -> None:
    assert mod.match_topic("orders.us.created", "orders.*.created", "amqp")["matched"] is True
    assert mod.match_topic("orders.us.east.created", "orders.*.created", "amqp")["matched"] is False
    assert mod.match_topic("orders.us.east.created", "orders.#", "amqp")["matched"] is True
    assert mod.match_topic("orders", "orders.#", "amqp")["matched"] is True

    assert mod.match_topic("sensors/floor1/temp", "sensors/+/temp", "mqtt")["matched"] is True
    assert mod.match_topic("sensors/floor1/room2/temp", "sensors/#", "mqtt")["matched"] is True
    assert mod.handle_tool("match_topic", {"topic": "a/b", "pattern": "a/#/b", "dialect": "mqtt"})["ok"] is False


def test_route_event_fanout_and_predicates() -> None:
    subs = [
        {"id": "s1", "pattern": "orders.*", "target": "billing", "filter": {"amount": {"gte": 100}}},
        {"id": "s2", "pattern": "orders.#", "target": "analytics", "filter": {"meta.region": {"in": ["us", "jp"]}}},
        {"id": "s3", "pattern": "orders.*", "target": "audit", "filter": {"tags": {"contains": "vip"}}},
        {"id": "s4", "pattern": "orders.*", "target": "disabled-q", "enabled": False},
    ]
    event = {
        "id": "e1",
        "topic": "orders.paid",
        "payload": {"amount": 250, "meta": {"region": "us"}, "tags": ["vip", "fast"]},
    }
    res = mod.route_event(event, subs)
    assert res["targets"] == ["billing", "analytics", "audit"]
    assert res["fanout_count"] == 3
    assert res["routed_to_dlq"] is False


def test_route_event_dlq_and_drop_and_exclusive() -> None:
    subs = [
        {"id": "spam", "pattern": "mail.spam.#", "action": "drop", "priority": 10, "stop_on_match": True},
        {"id": "inbox", "pattern": "mail.#", "target": "inbox-svc", "priority": 1},
    ]
    dropped = mod.route_event({"topic": "mail.spam.promo", "payload": {}}, subs)
    assert dropped["targets"] == []
    assert dropped["dropped_by"] == ["spam"]
    assert dropped["routed_to_dlq"] is False

    unmatched = mod.route_event({"topic": "billing.invoice", "payload": {}}, subs, dlq_topic="dlq.billing")
    assert unmatched["routed_to_dlq"] is True
    assert unmatched["dlq_topic"] == "dlq.billing"


def test_predicate_operators_regex_exists_neq() -> None:
    subs = [
        {
            "id": "ops",
            "pattern": "alerts.#",
            "target": "pager",
            "filter": {
                "service": {"regex": r"^api-"},
                "env": {"neq": "dev"},
                "trace_id": {"exists": True},
            },
        }
    ]
    ok = mod.route_event({"topic": "alerts.cpu", "payload": {"service": "api-core", "env": "prod", "trace_id": "t1"}}, subs)
    miss = mod.route_event({"topic": "alerts.cpu", "payload": {"service": "api-core", "env": "prod"}}, subs)
    assert ok["targets"] == ["pager"]
    assert miss["routed_to_dlq"] is True


def test_simulate_stream_dedupe_and_counts() -> None:
    subs = [{"id": "s1", "pattern": "job.*", "target": "worker"}]
    events = [
        {"id": "j1", "topic": "job.run", "payload": {}},
        {"id": "j1", "topic": "job.run", "payload": {}},
        {"id": "j2", "topic": "job.done", "payload": {}},
        {"id": "j3", "topic": "other.event", "payload": {}},
    ]
    res = mod.simulate_stream(events, subs, dedupe_by_id=True)
    assert res["total_events"] == 4
    assert res["duplicate_events"] == 1
    assert res["target_delivery_counts"] == {"worker": 2}
    assert res["dlq_count"] == 1


def test_audit_subscriptions_detects_shadow_dup_catchall() -> None:
    subs = [
        {"id": "catch", "pattern": "#", "target": "all", "priority": 10, "stop_on_match": True},
        {"id": "catch_dup", "pattern": "#", "target": "all", "priority": 10, "stop_on_match": True},
        {"id": "sub_orders", "pattern": "orders.*", "target": "orders-svc", "priority": 1},
    ]
    audit = mod.audit_subscriptions(subs, "amqp")
    assert audit["valid"] is True
    assert audit["clean"] is False
    assert any(d["sub_a"] == "catch" and d["sub_b"] == "catch_dup" for d in audit["duplicates"])
    assert any(s["shadowed"] == "sub_orders" and s["by"] == "catch" for s in audit["shadowed"])
    assert any(w["code"] == "unfiltered_catch_all" for w in audit["warnings"])


def test_audit_subscriptions_catches_invalid_mqtt() -> None:
    audit = mod.audit_subscriptions([{"id": "bad", "pattern": "a/#/b"}, {"id": "bad", "pattern": "a/+x"}], "mqtt")
    assert audit["valid"] is False
    assert len(audit["errors"]) >= 3


def test_explain_route_trace_details() -> None:
    subs = [
        {"id": "s1", "pattern": "orders.*", "target": "t1", "filter": {"total": {"gt": 50}}},
        {"id": "s2", "pattern": "users.*", "target": "t2"},
    ]
    tr = mod.explain_route({"topic": "orders.new", "payload": {"total": 20}}, subs)
    statuses = {item["id"]: item["status"] for item in tr["trace"]}
    assert statuses == {"s1": "filter_miss", "s2": "topic_miss"}
    assert tr["routed_to_dlq"] is True


def test_cli_and_error_handling(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"topic": "a.b.c", "pattern": "a.*.c"})
    assert mod.main(["--tool", "match_topic", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["matched"] is True

    assert mod.main(["--tool", "match_topic", "--args", "{bad"]) == 2
