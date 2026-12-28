"""Delta-Watermark & Batch Pagination Planner - stdlib only.

Models watermark-based mobile delta sync windows, tombstone TTL safety,
cellular byte-capped batch slicing, and interrupted-sync resume checkpoints.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-offline-sync-plan"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "evaluate_sync_window",
        "description": "Decide delta_sync vs full_resync based on client watermark lag and server tombstone retention TTL.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "client_watermark_ts": {"type": "integer", "description": "Last committed client watermark epoch seconds."},
                "server_watermark_ts": {"type": "integer", "description": "Current server high-watermark epoch seconds."},
                "tombstone_ttl_days": {"type": "number", "description": "Server tombstone retention window in days (default 30)."},
                "safety_margin_days": {"type": "number", "description": "Buffer before tombstone expiry (default 2)."},
            },
            "required": ["client_watermark_ts", "server_watermark_ts"],
        },
    },
    {
        "name": "plan_delta_batches",
        "description": "Pack pending sync records into cellular-safe byte-capped and count-capped batches.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "records": {"type": "array", "description": "List of {id, watermark, bytes, op} change descriptors."},
                "max_batch_bytes": {"type": "integer", "description": "Maximum payload bytes per batch (default 131072)."},
                "max_batch_items": {"type": "integer", "description": "Maximum records per batch (default 50)."},
            },
            "required": ["records"],
        },
    },
    {
        "name": "build_resume_checkpoint",
        "description": "Compute exact resume watermark and remaining batch count after an interrupted sync.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "batches": {"type": "array", "description": "Batch plan emitted by plan_delta_batches."},
                "committed_batch_count": {"type": "integer", "description": "Number of batches durably committed before interruption."},
                "initial_watermark": {"type": "integer", "description": "Starting watermark before this sync run (default 0)."},
            },
            "required": ["batches", "committed_batch_count"],
        },
    },
    {
        "name": "audit_tombstone_coverage",
        "description": "Audit deletion tombstones for missing IDs, expired retention TTL, and duplicate version markers.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tombstones": {"type": "array", "description": "List of {id, deleted_at, version} tombstone records."},
                "now_ts": {"type": "integer", "description": "Current Unix epoch seconds."},
                "ttl_days": {"type": "number", "description": "Retention TTL in days (default 30)."},
            },
            "required": ["tombstones", "now_ts"],
        },
    },
]


def evaluate_sync_window(
    client_watermark_ts: int,
    server_watermark_ts: int,
    tombstone_ttl_days: float = 30.0,
    safety_margin_days: float = 2.0,
) -> dict[str, Any]:
    """Determine whether delta sync is safe or full resync is required."""
    c_wm = int(client_watermark_ts)
    s_wm = int(server_watermark_ts)
    ttl_sec = max(1.0, float(tombstone_ttl_days)) * 86400.0
    margin_sec = max(0.0, float(safety_margin_days)) * 86400.0

    if c_wm > s_wm:
        return {
            "mode": "full_resync",
            "safe_for_delta": False,
            "reason": "client_watermark_ahead_of_server",
            "lag_seconds": c_wm - s_wm,
            "lag_days": round((c_wm - s_wm) / 86400.0, 2),
        }

    lag_sec = s_wm - c_wm
    usable_ttl = max(0.0, ttl_sec - margin_sec)
    if lag_sec > usable_ttl:
        return {
            "mode": "full_resync",
            "safe_for_delta": False,
            "reason": "tombstone_window_expired",
            "lag_seconds": lag_sec,
            "lag_days": round(lag_sec / 86400.0, 2),
            "effective_ttl_days": round(usable_ttl / 86400.0, 2),
        }

    return {
        "mode": "delta_sync",
        "safe_for_delta": True,
        "reason": "within_tombstone_window",
        "lag_seconds": lag_sec,
        "lag_days": round(lag_sec / 86400.0, 2),
        "remaining_margin_days": round((usable_ttl - lag_sec) / 86400.0, 2),
        "window": {"since": c_wm, "until": s_wm},
    }


def plan_delta_batches(
    records: list[dict[str, Any]],
    max_batch_bytes: int = 131072,
    max_batch_items: int = 50,
) -> dict[str, Any]:
    """Slice ordered delta records into cellular-safe byte- and count-capped batches."""
    if not isinstance(records, list):
        raise ValueError("records must be a list")
    byte_cap = max(256, int(max_batch_bytes))
    item_cap = max(1, int(max_batch_items))

    ordered = sorted(
        (r for r in records if isinstance(r, dict)),
        key=lambda r: (int(r.get("watermark", 0)), str(r.get("id") or "")),
    )

    batches: list[dict[str, Any]] = []
    cur_items: list[dict[str, Any]] = []
    cur_bytes = 0
    oversized: list[str] = []

    def _flush() -> None:
        nonlocal cur_items, cur_bytes
        if not cur_items:
            return
        b_idx = len(batches) + 1
        batches.append(
            {
                "batch": b_idx,
                "item_count": len(cur_items),
                "total_bytes": cur_bytes,
                "min_watermark": int(cur_items[0].get("watermark", 0)),
                "max_watermark": int(cur_items[-1].get("watermark", 0)),
                "ids": [str(it.get("id") or "") for it in cur_items],
            }
        )
        cur_items = []
        cur_bytes = 0

    for rec in ordered:
        r_bytes = max(0, int(rec.get("bytes", 0)))
        if r_bytes > byte_cap:
            oversized.append(str(rec.get("id") or ""))
        if cur_items and (len(cur_items) >= item_cap or cur_bytes + r_bytes > byte_cap):
            _flush()
        cur_items.append(rec)
        cur_bytes += r_bytes
    _flush()

    total_bytes = sum(b["total_bytes"] for b in batches)
    return {
        "record_count": len(ordered),
        "batch_count": len(batches),
        "total_bytes": total_bytes,
        "max_batch_bytes": byte_cap,
        "max_batch_items": item_cap,
        "oversized_record_ids": oversized,
        "batches": batches,
    }


def build_resume_checkpoint(
    batches: list[dict[str, Any]],
    committed_batch_count: int,
    initial_watermark: int = 0,
) -> dict[str, Any]:
    """Compute exact resume watermark and remaining work after interruption."""
    if not isinstance(batches, list):
        raise ValueError("batches must be a list")
    committed = max(0, min(len(batches), int(committed_batch_count)))
    if committed == 0:
        resume_wm = int(initial_watermark)
    else:
        resume_wm = int(batches[committed - 1].get("max_watermark", initial_watermark))

    remaining = batches[committed:]
    remaining_items = sum(int(b.get("item_count", 0)) for b in remaining)
    remaining_bytes = sum(int(b.get("total_bytes", 0)) for b in remaining)
    pct_done = round((committed / len(batches)) * 100.0, 2) if batches else 100.0
    return {
        "complete": committed == len(batches),
        "total_batches": len(batches),
        "committed_batches": committed,
        "remaining_batches": len(remaining),
        "progress_pct": pct_done,
        "resume_watermark": resume_wm,
        "remaining_items": remaining_items,
        "remaining_bytes": remaining_bytes,
    }


def audit_tombstone_coverage(
    tombstones: list[dict[str, Any]],
    now_ts: int,
    ttl_days: float = 30.0,
) -> dict[str, Any]:
    """Audit deletion tombstones for missing IDs, expiry, and duplicate versions."""
    if not isinstance(tombstones, list):
        raise ValueError("tombstones must be a list")
    cutoff = int(now_ts) - int(math.ceil(max(1.0, float(ttl_days)) * 86400.0))
    seen_ver: set[tuple[str, Any]] = set()
    expired: list[str] = []
    missing_id_count = 0
    duplicates: list[str] = []

    for tb in tombstones:
        if not isinstance(tb, dict):
            continue
        tid = str(tb.get("id") or "").strip()
        if not tid:
            missing_id_count += 1
            continue
        del_at = int(tb.get("deleted_at", 0))
        if del_at < cutoff:
            expired.append(tid)
        ver = tb.get("version")
        key = (tid, ver)
        if key in seen_ver:
            duplicates.append(tid)
        seen_ver.add(key)

    return {
        "total_tombstones": len(tombstones),
        "missing_id_count": missing_id_count,
        "expired_count": len(expired),
        "expired_ids": sorted(set(expired))[:20],
        "duplicate_count": len(duplicates),
        "clean_gc_ready": len(expired) > 0,
        "valid": missing_id_count == 0 and not duplicates,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "evaluate_sync_window":
        return evaluate_sync_window(
            client_watermark_ts=args["client_watermark_ts"],
            server_watermark_ts=args["server_watermark_ts"],
            tombstone_ttl_days=args.get("tombstone_ttl_days", 30.0),
            safety_margin_days=args.get("safety_margin_days", 2.0),
        )
    if name == "plan_delta_batches":
        return plan_delta_batches(
            records=args["records"],
            max_batch_bytes=args.get("max_batch_bytes", 131072),
            max_batch_items=args.get("max_batch_items", 50),
        )
    if name == "build_resume_checkpoint":
        return build_resume_checkpoint(
            batches=args["batches"],
            committed_batch_count=args["committed_batch_count"],
            initial_watermark=args.get("initial_watermark", 0),
        )
    if name == "audit_tombstone_coverage":
        return audit_tombstone_coverage(
            tombstones=args["tombstones"],
            now_ts=args["now_ts"],
            ttl_days=args.get("ttl_days", 30.0),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Delta-Watermark & Batch Pagination Planner CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments string for the tool.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0

    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>")

    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (json.JSONDecodeError, KeyError, ValueError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
