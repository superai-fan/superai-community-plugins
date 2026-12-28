"""Mobile Offline-First Sync Queue Simulator - stdlib only.

Simulates offline mutation queue deduplication/coalescing, optimistic state
projection, vector-clock comparison, LWW/server/client/manual conflict merges,
and deterministic exponential-backoff reconnect draining.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from typing import Any

PLUGIN_ID = "superai-offline-queue-sim"

VALID_OPS = ("create", "update", "delete")
VALID_STRATEGIES = ("lww", "server_wins", "client_wins", "manual_review")

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compact_mutation_queue",
        "description": "Deduplicate offline mutations by idempotency_key, coalesce per-entity updates/deletes, and project optimistic state.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mutations": {"type": "array", "description": "List of {idempotency_key, entity_id, op, fields, ts} mutation dicts."},
                "base_state": {"type": "object", "description": "Optional initial entity_id -> field dict snapshot."},
            },
            "required": ["mutations"],
        },
    },
    {
        "name": "compare_vector_clocks",
        "description": "Compare two vector clocks and return their causal relation (equal, before, after, concurrent) plus merged clock.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "clock_a": {"type": "object", "description": "First actor -> counter map."},
                "clock_b": {"type": "object", "description": "Second actor -> counter map."},
            },
            "required": ["clock_a", "clock_b"],
        },
    },
    {
        "name": "merge_entity_states",
        "description": "Reconcile local and remote entity record versions using vector clocks and a conflict resolution strategy.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "entity_id": {"type": "string", "description": "Entity identifier."},
                "local": {"type": "object", "description": "Local record {fields, clock, ts, actor}."},
                "remote": {"type": "object", "description": "Remote record {fields, clock, ts, actor}."},
                "strategy": {"type": "string", "enum": list(VALID_STRATEGIES), "description": "Conflict policy (default lww)."},
            },
            "required": ["entity_id", "local", "remote"],
        },
    },
    {
        "name": "simulate_reconnect_drain",
        "description": "Simulate draining an offline mutation batch with exponential backoff, deterministic jitter, retries, and DLQ handling.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "queue_size": {"type": "integer", "description": "Number of queued operations to drain."},
                "batch_size": {"type": "integer", "description": "Operations per sync request (default 5)."},
                "failure_rate": {"type": "number", "description": "Simulated transient failure probability 0..0.95 (default 0.25)."},
                "base_backoff_ms": {"type": "integer", "description": "Initial backoff in milliseconds (default 500)."},
                "max_backoff_ms": {"type": "integer", "description": "Maximum backoff cap in milliseconds (default 15000)."},
                "max_retries": {"type": "integer", "description": "Max retries per batch before moving to DLQ (default 4)."},
                "seed": {"type": "integer", "description": "Deterministic simulation seed (default 42)."},
            },
            "required": ["queue_size"],
        },
    },
]


def _clean_clock(raw: Any, label: str) -> dict[str, int]:
    if not isinstance(raw, dict):
        raise ValueError(f"{label} must be an object mapping actor -> non-negative int")
    out: dict[str, int] = {}
    for k, v in raw.items():
        if isinstance(v, bool) or not isinstance(v, int) or v < 0:
            raise ValueError(f"{label}[{k!r}] must be a non-negative integer")
        out[str(k)] = v
    return out


def compare_vector_clocks(clock_a: dict[str, int], clock_b: dict[str, int]) -> dict[str, Any]:
    """Compare two vector clocks for causality and compute their component-wise merge."""
    ca = _clean_clock(clock_a, "clock_a")
    cb = _clean_clock(clock_b, "clock_b")
    keys = sorted(set(ca) | set(cb))

    a_less = False
    b_less = False
    merged: dict[str, int] = {}
    for k in keys:
        va = ca.get(k, 0)
        vb = cb.get(k, 0)
        if va < vb:
            a_less = True
        elif va > vb:
            b_less = True
        merged[k] = max(va, vb)

    if not a_less and not b_less:
        relation = "equal"
    elif a_less and not b_less:
        relation = "before"
    elif b_less and not a_less:
        relation = "after"
    else:
        relation = "concurrent"

    return {
        "relation": relation,
        "is_conflict": relation == "concurrent",
        "merged_clock": merged,
    }


def compact_mutation_queue(
    mutations: list[dict[str, Any]],
    base_state: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Deduplicate mutations by idempotency_key and coalesce per-entity operations."""
    if not isinstance(mutations, list):
        raise ValueError("mutations must be a list")

    seen_keys: set[str] = set()
    deduped_count = 0
    entity_state: dict[str, dict[str, Any]] = {
        str(eid): dict(vals) for eid, vals in (base_state or {}).items() if isinstance(vals, dict)
    }
    pending: dict[str, dict[str, Any]] = {}

    for idx, raw in enumerate(mutations):
        if not isinstance(raw, dict):
            raise ValueError(f"mutations[{idx}] must be an object")
        idem = str(raw.get("idempotency_key") or "").strip()
        if idem:
            if idem in seen_keys:
                deduped_count += 1
                continue
            seen_keys.add(idem)

        eid = str(raw.get("entity_id") or "").strip()
        if not eid:
            raise ValueError(f"mutations[{idx}]: entity_id is required")
        op = str(raw.get("op") or "update").strip().lower()
        if op not in VALID_OPS:
            raise ValueError(f"mutations[{idx}]: unsupported op '{op}'")
        fields = raw.get("fields") or {}
        if not isinstance(fields, dict):
            raise ValueError(f"mutations[{idx}]: fields must be an object")
        ts = int(raw.get("ts", idx))

        # Apply to optimistic projection
        if op == "delete":
            entity_state.pop(eid, None)
        else:
            cur = entity_state.setdefault(eid, {})
            cur.update(fields)

        # Coalesce pending queue entry
        existing = pending.get(eid)
        if existing is None:
            pending[eid] = {
                "entity_id": eid,
                "op": op,
                "fields": {} if op == "delete" else dict(fields),
                "ts": ts,
                "idempotency_key": idem or f"coalesced-{eid}-{ts}",
                "merged_ops": 1,
            }
        else:
            prev_op = existing["op"]
            if op == "delete":
                if prev_op == "create":
                    # Created and deleted offline before ever syncing -> cancel out completely
                    del pending[eid]
                else:
                    existing["op"] = "delete"
                    existing["fields"] = {}
                    existing["ts"] = max(existing["ts"], ts)
                    existing["merged_ops"] += 1
            elif op == "create":
                existing["op"] = "create"
                existing["fields"] = dict(fields)
                existing["ts"] = max(existing["ts"], ts)
                existing["merged_ops"] += 1
            else:
                if prev_op == "delete":
                    existing["op"] = "create"
                    existing["fields"] = dict(fields)
                else:
                    existing["fields"].update(fields)
                existing["ts"] = max(existing["ts"], ts)
                existing["merged_ops"] += 1

    compacted = sorted(pending.values(), key=lambda item: (item["ts"], item["entity_id"]))
    reduction = round(1.0 - (len(compacted) / len(mutations)), 4) if mutations else 0.0
    return {
        "input_count": len(mutations),
        "output_count": len(compacted),
        "deduped_count": deduped_count,
        "coalesced_count": max(0, len(mutations) - deduped_count - len(compacted)),
        "reduction_ratio": reduction,
        "compacted_queue": compacted,
        "optimistic_state": entity_state,
    }


def merge_entity_states(
    entity_id: str,
    local: dict[str, Any],
    remote: dict[str, Any],
    strategy: str = "lww",
) -> dict[str, Any]:
    """Merge local and remote entity records using vector clocks and conflict strategy."""
    eid = str(entity_id or "").strip()
    if not eid:
        raise ValueError("entity_id must be a non-empty string")
    strat = str(strategy or "lww").strip().lower()
    if strat not in VALID_STRATEGIES:
        raise ValueError(f"Unsupported strategy '{strat}'")

    l_fields = dict(local.get("fields") or {})
    r_fields = dict(remote.get("fields") or {})
    l_ts = int(local.get("ts", 0))
    r_ts = int(remote.get("ts", 0))
    l_actor = str(local.get("actor") or "local")
    r_actor = str(remote.get("actor") or "remote")

    clk = compare_vector_clocks(local.get("clock") or {}, remote.get("clock") or {})
    rel = clk["relation"]

    if rel in ("equal", "after"):
        return {
            "entity_id": eid,
            "resolution": "fast_forward_local" if rel == "after" else "no_conflict_equal",
            "needs_manual_review": False,
            "clock_relation": rel,
            "merged_clock": clk["merged_clock"],
            "merged_fields": l_fields,
            "conflicting_keys": [],
        }
    if rel == "before":
        return {
            "entity_id": eid,
            "resolution": "fast_forward_remote",
            "needs_manual_review": False,
            "clock_relation": rel,
            "merged_clock": clk["merged_clock"],
            "merged_fields": r_fields,
            "conflicting_keys": [],
        }

    # Concurrent update -> field-level reconciliation
    all_keys = sorted(set(l_fields) | set(r_fields))
    merged_fields: dict[str, Any] = {}
    conflicting_keys: list[str] = []

    for key in all_keys:
        in_l = key in l_fields
        in_r = key in r_fields
        if in_l and not in_r:
            merged_fields[key] = l_fields[key]
        elif in_r and not in_l:
            merged_fields[key] = r_fields[key]
        elif l_fields[key] == r_fields[key]:
            merged_fields[key] = l_fields[key]
        else:
            conflicting_keys.append(key)
            if strat == "client_wins":
                merged_fields[key] = l_fields[key]
            elif strat == "server_wins":
                merged_fields[key] = r_fields[key]
            elif strat == "lww":
                if l_ts > r_ts or (l_ts == r_ts and l_actor >= r_actor):
                    merged_fields[key] = l_fields[key]
                else:
                    merged_fields[key] = r_fields[key]
            else:
                merged_fields[key] = {"local": l_fields[key], "remote": r_fields[key]}

    needs_review = strat == "manual_review" and bool(conflicting_keys)
    return {
        "entity_id": eid,
        "resolution": "manual_review_required" if needs_review else f"merged_{strat}",
        "needs_manual_review": needs_review,
        "clock_relation": rel,
        "merged_clock": clk["merged_clock"],
        "merged_fields": merged_fields,
        "conflicting_keys": conflicting_keys,
    }


def _det_float(seed: int, step: int) -> float:
    digest = hashlib.sha256(f"{seed}:{step}".encode("ascii")).digest()
    val = int.from_bytes(digest[:4], "big")
    return val / 0xFFFFFFFF


def simulate_reconnect_drain(
    queue_size: int,
    batch_size: int = 5,
    failure_rate: float = 0.25,
    base_backoff_ms: int = 500,
    max_backoff_ms: int = 15000,
    max_retries: int = 4,
    seed: int = 42,
) -> dict[str, Any]:
    """Simulate draining an offline queue with exponential backoff and DLQ."""
    if isinstance(queue_size, bool) or not isinstance(queue_size, int) or queue_size < 0:
        raise ValueError("queue_size must be a non-negative integer")
    b_size = max(1, min(100, int(batch_size)))
    fail_p = max(0.0, min(0.95, float(failure_rate)))
    base_ms = max(50, min(60000, int(base_backoff_ms)))
    cap_ms = max(base_ms, min(300000, int(max_backoff_ms)))
    retry_cap = max(0, min(10, int(max_retries)))

    remaining = queue_size
    delivered = 0
    dlq = 0
    total_attempts = 0
    total_elapsed_ms = 0
    batch_idx = 0
    events: list[dict[str, Any]] = []
    rng_step = 0

    while remaining > 0:
        batch_idx += 1
        cur_batch = min(b_size, remaining)
        remaining -= cur_batch
        succeeded = False
        batch_attempts = 0
        batch_delay_ms = 0

        for attempt in range(retry_cap + 1):
            total_attempts += 1
            batch_attempts += 1
            rng_step += 1
            roll = _det_float(seed, rng_step)
            if roll >= fail_p:
                succeeded = True
                break
            if attempt < retry_cap:
                raw_delay = min(cap_ms, base_ms * (2 ** attempt))
                rng_step += 1
                jitter_factor = 0.75 + 0.5 * _det_float(seed, rng_step)
                delay = int(min(cap_ms, round(raw_delay * jitter_factor)))
                batch_delay_ms += delay
                total_elapsed_ms += delay

        if succeeded:
            delivered += cur_batch
            status = "delivered"
        else:
            dlq += cur_batch
            status = "dlq"
        total_elapsed_ms += 120  # nominal request latency
        events.append(
            {
                "batch": batch_idx,
                "size": cur_batch,
                "attempts": batch_attempts,
                "backoff_ms": batch_delay_ms,
                "status": status,
            }
        )

    return {
        "queue_size": queue_size,
        "batch_count": batch_idx,
        "delivered": delivered,
        "dlq": dlq,
        "total_attempts": total_attempts,
        "total_elapsed_ms": total_elapsed_ms,
        "total_elapsed_seconds": round(total_elapsed_ms / 1000.0, 2),
        "success_rate": round((delivered / queue_size), 4) if queue_size else 1.0,
        "events": events,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")

    if name == "compact_mutation_queue":
        return compact_mutation_queue(
            mutations=args["mutations"],
            base_state=args.get("base_state"),
        )
    if name == "compare_vector_clocks":
        return compare_vector_clocks(
            clock_a=args["clock_a"],
            clock_b=args["clock_b"],
        )
    if name == "merge_entity_states":
        return merge_entity_states(
            entity_id=args["entity_id"],
            local=args["local"],
            remote=args["remote"],
            strategy=args.get("strategy", "lww"),
        )
    if name == "simulate_reconnect_drain":
        return simulate_reconnect_drain(
            queue_size=args["queue_size"],
            batch_size=args.get("batch_size", 5),
            failure_rate=args.get("failure_rate", 0.25),
            base_backoff_ms=args.get("base_backoff_ms", 500),
            max_backoff_ms=args.get("max_backoff_ms", 15000),
            max_retries=args.get("max_retries", 4),
            seed=args.get("seed", 42),
        )
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mobile Offline-First Sync Queue Simulator CLI")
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
