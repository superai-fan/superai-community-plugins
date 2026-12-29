"""Webhook Event Batching & Byte-Cap Packer (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from typing import Any

PLUGIN_ID = "superai-webhook-batch-pack"

ENVELOPE_OVERHEAD_BYTES = 128


def _json_bytes(obj: Any) -> int:
    return len(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def _batch_digest(events: list[dict[str, Any]]) -> str:
    body = json.dumps(events, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(body.encode("utf-8")).hexdigest()[:16]


def _normalize_events(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(events, list) or not events:
        raise ValueError("events must be a non-empty list.")
    result: list[dict[str, Any]] = []
    for idx, entry in enumerate(events):
        if not isinstance(entry, dict):
            raise ValueError(f"Event entry {idx} must be an object.")
        eid = str(entry.get("id", f"evt-{idx + 1}")).strip()
        partition = str(entry.get("partition", "default")).strip() or "default"
        payload = entry.get("payload", entry)
        result.append({"id": eid, "partition": partition, "payload": payload})
    return result


def pack_webhook_batches(
    events: list[dict[str, Any]],
    max_batch_bytes: int = 65536,
    max_events: int = 50,
    preserve_partition_order: bool = True,
    envelope_overhead_bytes: int = ENVELOPE_OVERHEAD_BYTES,
) -> dict[str, Any]:
    """Pack webhook events into byte-capped and count-capped delivery envelopes."""
    if max_batch_bytes <= envelope_overhead_bytes:
        raise ValueError("max_batch_bytes must exceed envelope_overhead_bytes.")
    if max_events < 1:
        raise ValueError("max_events must be >= 1.")
    if envelope_overhead_bytes < 0:
        raise ValueError("envelope_overhead_bytes must be non-negative.")

    items = _normalize_events(events)
    usable_cap = max_batch_bytes - envelope_overhead_bytes
    batches: list[dict[str, Any]] = []
    oversized: list[dict[str, Any]] = []

    def _emit_batch(part: str, chunk: list[dict[str, Any]], byte_size: int) -> None:
        if not chunk:
            return
        batches.append(
            {
                "batch_id": f"b-{len(batches) + 1:04d}",
                "partition": part,
                "event_count": len(chunk),
                "payload_bytes": byte_size,
                "envelope_bytes": byte_size + envelope_overhead_bytes,
                "digest": _batch_digest(chunk),
                "events": list(chunk),
            }
        )

    if preserve_partition_order:
        buckets: dict[str, list[dict[str, Any]]] = {}
        for item in items:
            buckets.setdefault(item["partition"], []).append(item)
        groups = [(part, evs) for part, evs in buckets.items()]
    else:
        groups = [("mixed", items)]

    for part, group_events in groups:
        cur_chunk: list[dict[str, Any]] = []
        cur_bytes = 0
        for ev in group_events:
            ev_bytes = _json_bytes(ev)
            if ev_bytes > usable_cap:
                oversized.append(
                    {
                        "id": ev["id"],
                        "partition": ev["partition"],
                        "event_bytes": ev_bytes,
                        "usable_cap_bytes": usable_cap,
                        "reason": "exceeds_max_batch_bytes",
                    }
                )
                continue
            sep = 1 if cur_chunk else 0
            if cur_chunk and (len(cur_chunk) >= max_events or cur_bytes + sep + ev_bytes > usable_cap):
                _emit_batch(part, cur_chunk, cur_bytes)
                cur_chunk = []
                cur_bytes = 0
                sep = 0
            cur_chunk.append(ev)
            cur_bytes += sep + ev_bytes
        _emit_batch(part, cur_chunk, cur_bytes)

    packed_count = sum(b["event_count"] for b in batches)
    reduction_pct = (
        round(((packed_count - len(batches)) / packed_count) * 100.0, 2)
        if packed_count > 0
        else 0.0
    )
    avg_util = (
        round(
            sum(b["envelope_bytes"] / max_batch_bytes for b in batches) / len(batches) * 100.0,
            2,
        )
        if batches
        else 0.0
    )
    return {
        "input_event_count": len(items),
        "packed_event_count": packed_count,
        "oversized_count": len(oversized),
        "batch_count": len(batches),
        "http_call_reduction_pct": reduction_pct,
        "avg_byte_utilization_pct": avg_util,
        "batches": batches,
        "oversized": oversized,
    }


def estimate_batch_savings(
    events: list[dict[str, Any]],
    max_batch_bytes: int = 65536,
    max_events: int = 50,
    cost_per_call_usd: float = 0.0001,
    preserve_partition_order: bool = True,
) -> dict[str, Any]:
    """Compare single-event delivery vs batched delivery call counts and costs."""
    if cost_per_call_usd < 0:
        raise ValueError("cost_per_call_usd must be non-negative.")
    packed = pack_webhook_batches(
        events,
        max_batch_bytes=max_batch_bytes,
        max_events=max_events,
        preserve_partition_order=preserve_partition_order,
    )
    single_calls = packed["packed_event_count"]
    batched_calls = packed["batch_count"]
    calls_saved = max(0, single_calls - batched_calls)
    return {
        "single_calls": single_calls,
        "batched_calls": batched_calls,
        "calls_saved": calls_saved,
        "http_call_reduction_pct": packed["http_call_reduction_pct"],
        "avg_byte_utilization_pct": packed["avg_byte_utilization_pct"],
        "oversized_count": packed["oversized_count"],
        "estimated_cost_before_usd": round(single_calls * cost_per_call_usd, 6),
        "estimated_cost_after_usd": round(batched_calls * cost_per_call_usd, 6),
        "estimated_savings_usd": round(calls_saved * cost_per_call_usd, 6),
    }


def unpack_and_verify_batches(
    batches: list[dict[str, Any]],
    expected_event_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Unpack envelopes and verify integrity digests and optional event completeness."""
    if not isinstance(batches, list):
        raise ValueError("batches must be a list.")
    digest_failures: list[str] = []
    seen_ids: list[str] = []
    for batch in batches:
        bid = str(batch.get("batch_id", "unknown"))
        evs = batch.get("events", [])
        expected_digest = str(batch.get("digest", ""))
        actual_digest = _batch_digest(evs)
        if expected_digest and actual_digest != expected_digest:
            digest_failures.append(bid)
        for ev in evs:
            seen_ids.append(str(ev.get("id", "")))

    missing_ids: list[str] = []
    duplicate_ids: list[str] = []
    checked: set[str] = set()
    for eid in seen_ids:
        if eid in checked:
            duplicate_ids.append(eid)
        checked.add(eid)
    if expected_event_ids is not None:
        exp_set = {str(e) for e in expected_event_ids}
        missing_ids = sorted(exp_set - checked)

    return {
        "valid": not digest_failures and not missing_ids and not duplicate_ids,
        "batch_count": len(batches),
        "event_count": len(seen_ids),
        "digest_failures": digest_failures,
        "missing_ids": missing_ids,
        "duplicate_ids": sorted(set(duplicate_ids)),
    }


def tune_batch_limits(
    events: list[dict[str, Any]],
    candidate_byte_caps: list[int] | None = None,
    candidate_max_events: list[int] | None = None,
    preserve_partition_order: bool = True,
) -> dict[str, Any]:
    """Sweep candidate byte/count caps to find the most efficient webhook batch config."""
    byte_caps = candidate_byte_caps or [2048, 8192, 32768, 65536]
    count_caps = candidate_max_events or [5, 10, 25, 50]
    trials: list[dict[str, Any]] = []
    for bcap in byte_caps:
        for ccap in count_caps:
            res = pack_webhook_batches(
                events,
                max_batch_bytes=int(bcap),
                max_events=int(ccap),
                preserve_partition_order=preserve_partition_order,
            )
            trials.append(
                {
                    "max_batch_bytes": int(bcap),
                    "max_events": int(ccap),
                    "batch_count": res["batch_count"],
                    "oversized_count": res["oversized_count"],
                    "http_call_reduction_pct": res["http_call_reduction_pct"],
                    "avg_byte_utilization_pct": res["avg_byte_utilization_pct"],
                }
            )
    trials.sort(
        key=lambda t: (
            t["oversized_count"],
            t["batch_count"],
            -t["avg_byte_utilization_pct"],
            t["max_batch_bytes"],
        )
    )
    return {
        "trials_evaluated": len(trials),
        "recommended": trials[0],
        "trials": trials[:6],
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "pack_webhook_batches",
        "description": "Pack outbound webhook events into byte-capped and count-capped batches with partition ordering.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "max_batch_bytes": {"type": "integer", "default": 65536},
                "max_events": {"type": "integer", "default": 50},
                "preserve_partition_order": {"type": "boolean", "default": True},
                "envelope_overhead_bytes": {"type": "integer", "default": 128},
            },
            "required": ["events"],
        },
    },
    {
        "name": "estimate_batch_savings",
        "description": "Compare single-event vs batched HTTP call volume, utilization, and delivery costs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "max_batch_bytes": {"type": "integer", "default": 65536},
                "max_events": {"type": "integer", "default": 50},
                "cost_per_call_usd": {"type": "number", "default": 0.0001},
                "preserve_partition_order": {"type": "boolean", "default": True},
            },
            "required": ["events"],
        },
    },
    {
        "name": "unpack_and_verify_batches",
        "description": "Unpack webhook envelopes and verify SHA-256 digests and event completeness.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "batches": {"type": "array", "items": {"type": "object"}},
                "expected_event_ids": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["batches"],
        },
    },
    {
        "name": "tune_batch_limits",
        "description": "Sweep candidate byte/count batch caps to pick the best packing configuration.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "candidate_byte_caps": {"type": "array", "items": {"type": "integer"}},
                "candidate_max_events": {"type": "array", "items": {"type": "integer"}},
                "preserve_partition_order": {"type": "boolean", "default": True},
            },
            "required": ["events"],
        },
    },
]

TOOL_HANDLERS = {
    "pack_webhook_batches": pack_webhook_batches,
    "estimate_batch_savings": estimate_batch_savings,
    "unpack_and_verify_batches": unpack_and_verify_batches,
    "tune_batch_limits": tune_batch_limits,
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
    parser = argparse.ArgumentParser(description="Webhook Event Batching & Byte-Cap Packer CLI")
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
