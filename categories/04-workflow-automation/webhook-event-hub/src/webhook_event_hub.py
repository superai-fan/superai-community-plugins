"""Offline HMAC-SHA256 webhook verifier, topic router, transformer, and DLQ manager."""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import sys
import time
from typing import Any, Callable

PLUGIN_ID = "superai-webhook-event-hub"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "verify_webhook",
        "description": "Verify an HMAC-SHA256 webhook signature with optional replay-window timestamp check.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload": {"type": "string"},
                "signature": {"type": "string"},
                "signing_key": {"type": "string"},
                "timestamp": {"type": "integer"},
                "now_ts": {"type": "integer"},
                "tolerance_seconds": {"type": "integer", "minimum": 1, "default": 300},
            },
            "required": ["payload", "signature", "signing_key"],
        },
    },
    {
        "name": "route_event",
        "description": "Route an event topic using wildcard patterns (* and #) and optional payload mapping.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string"},
                "routes": {"type": "array", "items": {"type": "object"}},
                "payload": {"type": "object", "default": {}},
            },
            "required": ["topic", "routes"],
        },
    },
    {
        "name": "transform_payload",
        "description": "Transform a JSON payload using dotted/indexed path mappings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload": {"type": "object"},
                "mapping": {"type": "object"},
            },
            "required": ["payload", "mapping"],
        },
    },
    {
        "name": "manage_dlq",
        "description": "Manage dead-letter queue records with enqueue, list, pop_retry, or purge actions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["enqueue", "list", "pop_retry", "purge"]},
                "queue": {"type": "array", "items": {"type": "object"}, "default": []},
                "event": {"type": "object"},
                "reason": {"type": "string", "default": "unrouted"},
                "max_items": {"type": "integer", "minimum": 1, "default": 10},
            },
            "required": ["action"],
        },
    },
]


def compute_signature(payload: str, signing_key: str, timestamp: int | None = None) -> str:
    body = f"{timestamp}.{payload}" if timestamp is not None else payload
    digest = hmac.new(signing_key.encode("utf-8"), body.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def verify_hmac_webhook(
    payload: str,
    signature: str,
    signing_key: str,
    timestamp: int | None = None,
    now_ts: int | None = None,
    tolerance_seconds: int = 300,
) -> dict[str, Any]:
    if not signing_key:
        raise ValueError("signing_key must not be empty")
    if tolerance_seconds <= 0:
        raise ValueError("tolerance_seconds must be positive")

    replay_ok = True
    skew_seconds: int | None = None
    if timestamp is not None:
        ref = int(now_ts) if now_ts is not None else int(time.time())
        skew_seconds = abs(ref - int(timestamp))
        replay_ok = skew_seconds <= tolerance_seconds

    expected_prefixed = compute_signature(payload, signing_key, timestamp=timestamp)
    expected_raw = expected_prefixed.split("=", 1)[1]
    provided = signature.strip()
    sig_ok = hmac.compare_digest(provided, expected_prefixed) or hmac.compare_digest(provided, expected_raw)

    valid = bool(sig_ok and replay_ok)
    reason = "ok"
    if not sig_ok:
        reason = "signature_mismatch"
    elif not replay_ok:
        reason = "timestamp_out_of_window"
    return {
        "valid": valid,
        "signature_ok": sig_ok,
        "replay_ok": replay_ok,
        "skew_seconds": skew_seconds,
        "reason": reason,
    }


def topic_matches(pattern: str, topic: str) -> bool:
    p_parts = pattern.split(".")
    t_parts = topic.split(".")

    def _match(pi: int, ti: int) -> bool:
        if pi == len(p_parts) and ti == len(t_parts):
            return True
        if pi == len(p_parts):
            return False
        token = p_parts[pi]
        if token == "#":
            if pi == len(p_parts) - 1:
                return True
            return any(_match(pi + 1, k) for k in range(ti, len(t_parts) + 1))
        if ti == len(t_parts):
            return False
        if token == "*" or token == t_parts[ti]:
            return _match(pi + 1, ti + 1)
        return False

    return _match(0, 0)


def extract_json_path(payload: Any, path: str) -> tuple[bool, Any]:
    expr = path.strip()
    if expr.startswith("$."):
        expr = expr[2:]
    elif expr == "$":
        return True, payload
    if not expr:
        return False, None

    current = payload
    for segment in expr.split("."):
        if isinstance(current, dict) and segment in current:
            current = current[segment]
        elif isinstance(current, list) and segment.isdigit():
            idx = int(segment)
            if 0 <= idx < len(current):
                current = current[idx]
            else:
                return False, None
        else:
            return False, None
    return True, current


def transform_json_payload(payload: dict[str, Any], mapping: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("payload must be a JSON object")
    if not isinstance(mapping, dict):
        raise ValueError("mapping must be a JSON object")
    out: dict[str, Any] = {}
    missing: list[str] = []
    for target_key, spec in mapping.items():
        if isinstance(spec, str):
            found, val = extract_json_path(payload, spec)
            if found:
                out[target_key] = val
            else:
                missing.append(spec)
        elif isinstance(spec, dict) and "path" in spec:
            found, val = extract_json_path(payload, str(spec["path"]))
            if found:
                out[target_key] = val
            elif "default" in spec:
                out[target_key] = spec["default"]
            else:
                missing.append(str(spec["path"]))
        else:
            raise ValueError(f"Unsupported mapping spec for {target_key!r}")
    return {"transformed": out, "missing_paths": missing}


def route_webhook_event(
    topic: str,
    routes: list[dict[str, Any]],
    payload: dict[str, Any] | None = None,
    dispatcher: Callable[[str, dict[str, Any]], Any] | None = None,
) -> dict[str, Any]:
    if not topic.strip():
        raise ValueError("topic must not be empty")
    body = payload if payload is not None else {}
    matched: list[dict[str, Any]] = []
    for route in routes:
        pattern = str(route.get("pattern", ""))
        target = str(route.get("target", ""))
        if not pattern or not target:
            continue
        if topic_matches(pattern, topic):
            mapping = route.get("mapping")
            delivered = body
            missing: list[str] = []
            if isinstance(mapping, dict):
                tr = transform_json_payload(body, mapping)
                delivered = tr["transformed"]
                missing = tr["missing_paths"]
            entry: dict[str, Any] = {
                "target": target,
                "pattern": pattern,
                "payload": delivered,
                "missing_paths": missing,
            }
            if dispatcher is not None:
                entry["callback_result"] = dispatcher(target, delivered)
            matched.append(entry)
    return {
        "topic": topic,
        "matched_count": len(matched),
        "deliveries": matched,
        "should_dlq": len(matched) == 0,
    }


def manage_dead_letter_queue(
    action: str,
    queue: list[dict[str, Any]] | None = None,
    event: dict[str, Any] | None = None,
    reason: str = "unrouted",
    max_items: int = 10,
) -> dict[str, Any]:
    items = list(queue or [])
    if action == "enqueue":
        if not isinstance(event, dict):
            raise ValueError("event object is required for enqueue")
        record = {
            "dlq_id": f"dlq-{len(items) + 1}",
            "reason": reason,
            "attempts": int(event.get("attempts", 0)) + 1,
            "event": event,
        }
        items.append(record)
        return {"action": "enqueue", "added": record, "count": len(items), "queue": items}
    if action == "list":
        return {"action": "list", "count": len(items), "queue": items}
    if action == "pop_retry":
        batch = items[: max(1, int(max_items))]
        remaining = items[len(batch) :]
        return {"action": "pop_retry", "retried": batch, "remaining_count": len(remaining), "queue": remaining}
    if action == "purge":
        purged = len(items)
        return {"action": "purge", "purged_count": purged, "queue": []}
    raise ValueError(f"Unsupported DLQ action: {action!r}")


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments or {}
    try:
        if tool_name == "verify_webhook":
            res = verify_hmac_webhook(
                payload=str(args.get("payload", "")),
                signature=str(args.get("signature", "")),
                signing_key=str(args.get("signing_key", "")),
                timestamp=args.get("timestamp"),
                now_ts=args.get("now_ts"),
                tolerance_seconds=int(args.get("tolerance_seconds", 300)),
            )
            return {"ok": True, "result": res}
        if tool_name == "route_event":
            res = route_webhook_event(
                topic=str(args.get("topic", "")),
                routes=args.get("routes", []),
                payload=args.get("payload", {}),
            )
            return {"ok": True, "result": res}
        if tool_name == "transform_payload":
            res = transform_json_payload(args.get("payload", {}), args.get("mapping", {}))
            return {"ok": True, "result": res}
        if tool_name == "manage_dlq":
            res = manage_dead_letter_queue(
                action=str(args.get("action", "")),
                queue=args.get("queue", []),
                event=args.get("event"),
                reason=str(args.get("reason", "unrouted")),
                max_items=int(args.get("max_items", 10)),
            )
            return {"ok": True, "result": res}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Webhook Event Hub plugin CLI")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 1
    out = handle_tool(ns.tool, parsed_args)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
