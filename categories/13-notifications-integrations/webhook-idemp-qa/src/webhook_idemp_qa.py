"""Webhook Idempotency & Ordering Test Lab (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import random
import sys
from typing import Any

PLUGIN_ID = "superai-webhook-idemp-qa"

MUTABLE_KEY_HINTS = ("timestamp", "attempt", "retry", "sent_at", "delivery_time", "nonce")
HIGH_COLLISION_HINTS = ("event_type", "status", "source", "region", "env")


def _normalize_events(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(events, list) or not events:
        raise ValueError("events must be a non-empty list.")
    normalized: list[dict[str, Any]] = []
    for idx, entry in enumerate(events):
        if not isinstance(entry, dict):
            raise ValueError(f"Event entry {idx} must be an object.")
        eid = str(entry.get("event_id", "")).strip()
        entity_id = str(entry.get("entity_id", "")).strip()
        if not eid or not entity_id:
            raise ValueError(f"Event entry {idx} requires non-empty event_id and entity_id.")
        seq = int(entry.get("seq", idx + 1))
        delivered_at = int(entry.get("delivered_at_seconds", idx * 10))
        normalized.append(
            {
                "event_id": eid,
                "entity_id": entity_id,
                "seq": seq,
                "state": entry.get("state", "unknown"),
                "delivered_at_seconds": delivered_at,
                "attempt": int(entry.get("attempt", 1)),
            }
        )
    return normalized


def generate_delivery_chaos(
    events: list[dict[str, Any]],
    duplicate_rate: float = 0.35,
    reorder_window: int = 2,
    max_delay_seconds: int = 120,
    seed: int = 42,
) -> dict[str, Any]:
    """Generate a deterministic chaotic webhook delivery stream with duplicates and reordering."""
    if not (0.0 <= duplicate_rate <= 1.0):
        raise ValueError("duplicate_rate must be between 0.0 and 1.0.")
    if reorder_window < 0 or max_delay_seconds < 0:
        raise ValueError("reorder_window and max_delay_seconds must be non-negative.")
    base = _normalize_events(events)
    rng = random.Random(seed)
    stream: list[dict[str, Any]] = []
    duplicates_added = 0

    for item in base:
        stream.append(dict(item))
        if rng.random() < duplicate_rate:
            dup = dict(item)
            dup["attempt"] = item["attempt"] + 1
            dup["delivered_at_seconds"] = item["delivered_at_seconds"] + rng.randint(1, max(1, max_delay_seconds))
            stream.append(dup)
            duplicates_added += 1

    if reorder_window > 0 and len(stream) > 1:
        for i in range(0, len(stream), max(2, reorder_window + 1)):
            end = min(len(stream), i + reorder_window + 1)
            window = stream[i:end]
            rng.shuffle(window)
            stream[i:end] = window

    return {
        "seed": seed,
        "canonical_count": len(base),
        "delivered_count": len(stream),
        "duplicates_added": duplicates_added,
        "deliveries": stream,
    }


def simulate_idempotent_consumer(
    deliveries: list[dict[str, Any]],
    ttl_seconds: int = 86400,
    use_idempotency: bool = True,
    use_sequence_watermark: bool = True,
) -> dict[str, Any]:
    """Simulate a webhook consumer with configurable idempotency TTL and sequence watermark."""
    if ttl_seconds < 0:
        raise ValueError("ttl_seconds must be non-negative.")
    stream = _normalize_events(deliveries)

    seen_events: dict[str, int] = {}
    watermarks: dict[str, int] = {}
    entity_state: dict[str, Any] = {}
    decisions: list[dict[str, Any]] = []

    applied = 0
    deduped = 0
    stale_dropped = 0
    ttl_expired_replays = 0

    for idx, item in enumerate(stream):
        eid = item["event_id"]
        ent = item["entity_id"]
        seq = item["seq"]
        ts = item["delivered_at_seconds"]

        if use_idempotency and eid in seen_events:
            age = ts - seen_events[eid]
            if ttl_seconds == 0 or age <= ttl_seconds:
                deduped += 1
                decisions.append(
                    {"index": idx, "event_id": eid, "entity_id": ent, "seq": seq, "action": "dedup_dropped"}
                )
                continue
            ttl_expired_replays += 1

        if use_sequence_watermark and ent in watermarks and seq <= watermarks[ent]:
            stale_dropped += 1
            decisions.append(
                {"index": idx, "event_id": eid, "entity_id": ent, "seq": seq, "action": "stale_dropped"}
            )
            continue

        seen_events[eid] = ts
        watermarks[ent] = seq
        entity_state[ent] = {"seq": seq, "state": item["state"], "event_id": eid}
        applied += 1
        decisions.append(
            {"index": idx, "event_id": eid, "entity_id": ent, "seq": seq, "action": "applied"}
        )

    return {
        "delivered_count": len(stream),
        "applied_count": applied,
        "dedup_dropped": deduped,
        "stale_dropped": stale_dropped,
        "ttl_expired_replays": ttl_expired_replays,
        "final_states": entity_state,
        "decisions": decisions,
    }


def verify_state_convergence(
    canonical_events: list[dict[str, Any]],
    deliveries: list[dict[str, Any]],
    ttl_seconds: int = 86400,
) -> dict[str, Any]:
    """Compare guarded vs naive consumer convergence against canonical highest-sequence state."""
    base = _normalize_events(canonical_events)
    expected: dict[str, dict[str, Any]] = {}
    for ev in sorted(base, key=lambda x: (x["entity_id"], x["seq"])):
        expected[ev["entity_id"]] = {"seq": ev["seq"], "state": ev["state"], "event_id": ev["event_id"]}

    guarded = simulate_idempotent_consumer(
        deliveries, ttl_seconds=ttl_seconds, use_idempotency=True, use_sequence_watermark=True
    )
    idemp_only = simulate_idempotent_consumer(
        deliveries, ttl_seconds=ttl_seconds, use_idempotency=True, use_sequence_watermark=False
    )
    naive = simulate_idempotent_consumer(
        deliveries, ttl_seconds=ttl_seconds, use_idempotency=False, use_sequence_watermark=False
    )

    def _mismatches(actual: dict[str, Any]) -> list[str]:
        bad: list[str] = []
        for ent, exp in sorted(expected.items()):
            if actual.get(ent) != exp:
                bad.append(ent)
        return bad

    g_bad = _mismatches(guarded["final_states"])
    i_bad = _mismatches(idemp_only["final_states"])
    n_bad = _mismatches(naive["final_states"])
    return {
        "entity_count": len(expected),
        "expected_states": expected,
        "guarded_converged": len(g_bad) == 0,
        "guarded_mismatches": g_bad,
        "idempotency_only_converged": len(i_bad) == 0,
        "idempotency_only_mismatches": i_bad,
        "naive_converged": len(n_bad) == 0,
        "naive_mismatches": n_bad,
    }


def audit_idempotency_key_spec(
    key_fields: list[str],
    ttl_seconds: int = 86400,
    max_retry_horizon_seconds: int = 172800,
) -> dict[str, Any]:
    """Audit candidate webhook idempotency key fields and TTL retention window."""
    if not isinstance(key_fields, list) or not key_fields:
        raise ValueError("key_fields must be a non-empty list.")
    if ttl_seconds < 0 or max_retry_horizon_seconds < 0:
        raise ValueError("TTL and retry horizon must be non-negative.")

    cleaned = [str(f).strip().lower() for f in key_fields if str(f).strip()]
    issues: list[dict[str, str]] = []
    for field in cleaned:
        if any(hint in field for hint in MUTABLE_KEY_HINTS):
            issues.append(
                {
                    "severity": "critical",
                    "code": "mutable_key_field",
                    "detail": f"Field '{field}' changes on retries and breaks idempotency.",
                }
            )
    if all(field in HIGH_COLLISION_HINTS for field in cleaned):
        issues.append(
            {
                "severity": "critical",
                "code": "high_collision_key",
                "detail": "Selected fields lack a unique event or entity identifier.",
            }
        )
    if ttl_seconds > 0 and ttl_seconds < max_retry_horizon_seconds:
        issues.append(
            {
                "severity": "high",
                "code": "ttl_shorter_than_retries",
                "detail": f"Store TTL ({ttl_seconds}s) is shorter than max retry horizon ({max_retry_horizon_seconds}s).",
            }
        )

    score = max(
        0,
        100 - sum(40 if i["severity"] == "critical" else 25 for i in issues),
    )
    return {
        "key_fields": cleaned,
        "safe": not any(i["severity"] == "critical" for i in issues),
        "score": score,
        "issues": issues,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "generate_delivery_chaos",
        "description": "Expand canonical webhook events into a seeded delivery stream with duplicates and reordering.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "duplicate_rate": {"type": "number", "default": 0.35},
                "reorder_window": {"type": "integer", "default": 2},
                "max_delay_seconds": {"type": "integer", "default": 120},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["events"],
        },
    },
    {
        "name": "simulate_idempotent_consumer",
        "description": "Replay webhook deliveries through idempotency-store and sequence-watermark guards.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "deliveries": {"type": "array", "items": {"type": "object"}},
                "ttl_seconds": {"type": "integer", "default": 86400},
                "use_idempotency": {"type": "boolean", "default": True},
                "use_sequence_watermark": {"type": "boolean", "default": True},
            },
            "required": ["deliveries"],
        },
    },
    {
        "name": "verify_state_convergence",
        "description": "Compare guarded vs idempotency-only vs naive consumer state convergence.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "canonical_events": {"type": "array", "items": {"type": "object"}},
                "deliveries": {"type": "array", "items": {"type": "object"}},
                "ttl_seconds": {"type": "integer", "default": 86400},
            },
            "required": ["canonical_events", "deliveries"],
        },
    },
    {
        "name": "audit_idempotency_key_spec",
        "description": "Audit webhook idempotency key field selection and TTL retention window.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "key_fields": {"type": "array", "items": {"type": "string"}},
                "ttl_seconds": {"type": "integer", "default": 86400},
                "max_retry_horizon_seconds": {"type": "integer", "default": 172800},
            },
            "required": ["key_fields"],
        },
    },
]

TOOL_HANDLERS = {
    "generate_delivery_chaos": generate_delivery_chaos,
    "simulate_idempotent_consumer": simulate_idempotent_consumer,
    "verify_state_convergence": verify_state_convergence,
    "audit_idempotency_key_spec": audit_idempotency_key_spec,
}


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    if name not in TOOL_HANDLERS:
        return {"ok": False, "plugin_id": PLUGIN_ID, "error": f"Unknown tool: {name}"}
    try:
        result = TOOL_HANDLERS[name](**(arguments or {}))
    except (TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Webhook Idempotency & Ordering Test Lab CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP TOOL_SPEC JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string")
    args = parser.parse_args(argv)

    if args.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not args.tool:
        parser.print_help()
        return 1
    try:
        parsed_args = json.loads(args.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    output = handle_tool_call(args.tool, parsed_args)
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0 if output.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
