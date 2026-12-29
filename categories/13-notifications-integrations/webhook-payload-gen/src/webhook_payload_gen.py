"""Sample Event & Webhook Fixture Generator (superai-webhook-payload-gen).

Pure Python 3.12 standard-library factory generating deterministic webhook
event fixtures across order, payment, PR, deploy, alert, and user-lifecycle
domains with schema metadata and RFC 2606 example URLs.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import random
import sys
from typing import Any

PLUGIN_ID = "superai-webhook-payload-gen"
DEFAULT_CALLBACK_URL = "https://hooks.example.org/webhooks/inbox"

EVENT_CATALOG: dict[str, dict[str, Any]] = {
    "order.paid": {"domain": "commerce", "schema_version": "1.2.0", "required_fields": ["order_id", "amount_cents", "currency"]},
    "payment.refunded": {"domain": "billing", "schema_version": "1.1.0", "required_fields": ["payment_id", "refund_cents", "reason"]},
    "pr.merged": {"domain": "engineering", "schema_version": "1.0.0", "required_fields": ["repo", "pr_number", "author"]},
    "deploy.completed": {"domain": "platform", "schema_version": "1.3.0", "required_fields": ["service", "version", "environment"]},
    "alert.firing": {"domain": "operations", "schema_version": "1.1.0", "required_fields": ["rule", "severity", "service"]},
    "user.registered": {"domain": "identity", "schema_version": "1.0.0", "required_fields": ["user_id", "email", "plan"]},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "list_event_catalog",
        "description": "List supported webhook event fixture types, domains, schema versions, and required fields.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "generate_webhook_fixture",
        "description": "Generate a deterministic webhook event fixture with envelope metadata, headers, and RFC 2606 callback URL.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "event_type": {"type": "string", "enum": list(EVENT_CATALOG.keys())},
                "seed": {"type": "integer", "default": 42},
                "timestamp": {"type": "string", "default": "2026-06-30T10:00:00Z"},
                "callback_url": {"type": "string", "default": DEFAULT_CALLBACK_URL},
                "overrides": {"type": "object", "default": {}},
            },
            "required": ["event_type"],
        },
    },
    {
        "name": "generate_fixture_batch",
        "description": "Generate a chronologically spaced batch of deterministic webhook fixtures across selected event types.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "event_types": {"type": "array", "items": {"type": "string"}},
                "count": {"type": "integer", "minimum": 1, "maximum": 50, "default": 6},
                "start_time": {"type": "string", "default": "2026-06-30T10:00:00Z"},
                "step_seconds": {"type": "integer", "minimum": 1, "default": 30},
                "seed": {"type": "integer", "default": 42},
            },
        },
    },
    {
        "name": "generate_edge_case_variants",
        "description": "Produce duplicate, out-of-order, missing-field, and stale-timestamp edge-case variants for a fixture.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "event_type": {"type": "string", "enum": list(EVENT_CATALOG.keys())},
                "seed": {"type": "integer", "default": 42},
                "timestamp": {"type": "string", "default": "2026-06-30T10:00:00Z"},
            },
            "required": ["event_type"],
        },
    },
]


def _parse_iso_utc(raw: str) -> datetime:
    text = str(raw or "").strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO-8601 timestamp: {raw!r}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _build_domain_data(event_type: str, rng: random.Random) -> dict[str, Any]:
    if event_type == "order.paid":
        return {
            "order_id": f"ord-{rng.randint(10000, 99999)}",
            "amount_cents": rng.choice([1900, 4900, 9900, 14900]),
            "currency": rng.choice(["USD", "EUR", "GBP"]),
            "customer_email": f"buyer-{rng.randint(10, 99)}@example.test",
            "receipt_url": f"https://status.example.test/orders/{rng.randint(100, 999)}",
        }
    if event_type == "payment.refunded":
        return {
            "payment_id": f"pay-{rng.randint(10000, 99999)}",
            "refund_cents": rng.choice([500, 1900, 4900]),
            "currency": "USD",
            "reason": rng.choice(["customer_cancelled", "duplicate_charge", "partial_return"]),
        }
    if event_type == "pr.merged":
        num = rng.randint(100, 999)
        return {
            "repo": rng.choice(["core-gateway", "notify-hub", "web-console"]),
            "pr_number": num,
            "author": rng.choice(["alice", "bob", "carol", "dave"]),
            "branch": "main",
            "diff_url": f"https://docs.example.com/prs/{num}",
        }
    if event_type == "deploy.completed":
        svc = rng.choice(["orders-api", "billing-worker", "digest-cron"])
        ver = f"v{rng.randint(1, 4)}.{rng.randint(0, 9)}.{rng.randint(0, 9)}"
        return {
            "service": svc,
            "version": ver,
            "environment": rng.choice(["staging", "prod"]),
            "duration_seconds": rng.randint(25, 180),
            "release_url": f"https://status.example.test/releases/{svc}/{ver}",
        }
    if event_type == "alert.firing":
        svc = rng.choice(["orders-db", "gateway", "cache-edge"])
        return {
            "rule": rng.choice(["high_latency_p99", "error_rate_spike", "queue_backlog"]),
            "severity": rng.choice(["SEV1", "SEV2", "SEV3"]),
            "service": svc,
            "runbook_url": f"https://docs.example.com/runbooks/{svc}",
        }
    return {
        "user_id": f"usr-{rng.randint(1000, 9999)}",
        "email": f"user-{rng.randint(100, 999)}@example.test",
        "plan": rng.choice(["free", "pro", "team"]),
        "locale": rng.choice(["en-US", "zh-CN"]),
    }


def list_event_catalog() -> dict[str, Any]:
    """Return metadata for all supported webhook event types."""
    return {
        "event_count": len(EVENT_CATALOG),
        "events": [{"event_type": k, **v} for k, v in EVENT_CATALOG.items()],
    }


def generate_webhook_fixture(
    event_type: str,
    seed: int = 42,
    timestamp: str = "2026-06-30T10:00:00Z",
    callback_url: str = DEFAULT_CALLBACK_URL,
    overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Generate a deterministic webhook fixture with envelope and headers."""
    ev = str(event_type or "").strip().lower()
    if ev not in EVENT_CATALOG:
        raise ValueError(f"Unsupported event_type: {event_type!r}. Available: {sorted(EVENT_CATALOG)}")
    cb = str(callback_url or DEFAULT_CALLBACK_URL).strip()
    if not (cb.lower().startswith("https://") or cb.lower().startswith("http://")):
        raise ValueError(f"Unsupported callback_url scheme: {callback_url!r}")
    dt = _parse_iso_utc(timestamp)
    ts_str = dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    rng = random.Random(int(seed))
    data = _build_domain_data(ev, rng)
    if isinstance(overrides, dict):
        data.update(overrides)

    meta = EVENT_CATALOG[ev]
    digest = hashlib.sha256(f"{ev}|{seed}|{ts_str}".encode("utf-8")).hexdigest()[:12]
    event_id = f"evt-{digest}"
    envelope = {
        "event_id": event_id,
        "idempotency_key": f"idem-{digest}",
        "event_type": ev,
        "domain": meta["domain"],
        "schema_version": meta["schema_version"],
        "timestamp": ts_str,
        "data": data,
    }
    headers = {
        "Content-Type": "application/json",
        "X-Event-Id": event_id,
        "X-Event-Type": ev,
        "X-Schema-Version": meta["schema_version"],
    }
    return {
        "callback_url": cb,
        "required_fields": list(meta["required_fields"]),
        "headers": headers,
        "payload": envelope,
    }


def generate_fixture_batch(
    event_types: list[str] | None = None,
    count: int = 6,
    start_time: str = "2026-06-30T10:00:00Z",
    step_seconds: int = 30,
    seed: int = 42,
) -> dict[str, Any]:
    """Generate a chronologically spaced batch of webhook fixtures."""
    cnt = int(count)
    step = int(step_seconds)
    if cnt < 1 or cnt > 50:
        raise ValueError("count must be between 1 and 50")
    if step < 1:
        raise ValueError("step_seconds must be >= 1")
    pool = [str(e).strip().lower() for e in (event_types or list(EVENT_CATALOG.keys())) if str(e).strip()]
    if not pool:
        raise ValueError("event_types cannot be empty")
    start_dt = _parse_iso_utc(start_time)

    fixtures = []
    for idx in range(cnt):
        ev = pool[idx % len(pool)]
        ts = (start_dt + timedelta(seconds=idx * step)).strftime("%Y-%m-%dT%H:%M:%SZ")
        fixtures.append(generate_webhook_fixture(ev, seed=int(seed) + idx, timestamp=ts))

    return {"count": len(fixtures), "fixtures": fixtures}


def generate_edge_case_variants(
    event_type: str,
    seed: int = 42,
    timestamp: str = "2026-06-30T10:00:00Z",
) -> dict[str, Any]:
    """Generate duplicate, out-of-order, missing-field, and stale variants."""
    base = generate_webhook_fixture(event_type, seed=seed, timestamp=timestamp)
    base_dt = _parse_iso_utc(timestamp)
    req_fields = base["required_fields"]

    dup_payload = json.loads(json.dumps(base["payload"]))
    stale_payload = json.loads(json.dumps(base["payload"]))
    stale_payload["event_id"] = base["payload"]["event_id"] + "-stale"
    stale_payload["timestamp"] = (base_dt - timedelta(hours=48)).strftime("%Y-%m-%dT%H:%M:%SZ")

    ooo_payload = json.loads(json.dumps(base["payload"]))
    ooo_payload["event_id"] = base["payload"]["event_id"] + "-ooo"
    ooo_payload["timestamp"] = (base_dt - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")

    missing_payload = json.loads(json.dumps(base["payload"]))
    missing_payload["event_id"] = base["payload"]["event_id"] + "-missing"
    dropped = req_fields[0] if req_fields else ""
    if dropped and dropped in missing_payload["data"]:
        del missing_payload["data"][dropped]

    return {
        "event_type": event_type,
        "variant_count": 4,
        "variants": [
            {"kind": "duplicate_delivery", "expected_behavior": "dedup_drop", "payload": dup_payload},
            {"kind": "stale_timestamp", "expected_behavior": "reject_skew", "payload": stale_payload},
            {"kind": "out_of_order", "expected_behavior": "watermark_check", "payload": ooo_payload},
            {"kind": "missing_required_field", "expected_behavior": "reject_schema_422", "dropped_field": dropped, "payload": missing_payload},
        ],
    }


TOOL_HANDLERS = {
    "list_event_catalog": list_event_catalog,
    "generate_webhook_fixture": generate_webhook_fixture,
    "generate_fixture_batch": generate_fixture_batch,
    "generate_edge_case_variants": generate_edge_case_variants,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        raise ValueError(f"Unknown tool: {name!r}. Available: {sorted(TOOL_HANDLERS)}")
    payload = arguments if arguments is not None else {}
    if not isinstance(payload, dict):
        raise ValueError("arguments must be a JSON object")
    result = TOOL_HANDLERS[name](**payload)
    return {"plugin_id": PLUGIN_ID, "tool": name, "ok": True, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sample Event & Webhook Fixture Generator CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specification JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.error("Either --list-tools or --tool must be provided")
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON in --args: {exc}"}), file=sys.stderr)
        return 2
    try:
        response = handle_tool_call(args.tool, parsed_args)
    except (ValueError, TypeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
