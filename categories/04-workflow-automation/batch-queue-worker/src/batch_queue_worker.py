"""Priority batch queue with token-bucket rate limiter, dedup, checkpoints, and metrics."""

from __future__ import annotations

import argparse
import heapq
import json
import sys
import time
from typing import Any, Callable

PLUGIN_ID = "superai-batch-queue-worker"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "process_batch",
        "description": "Process prioritized tasks with token-bucket rate limiting, idempotency dedup, checkpointing, and metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tasks": {"type": "array", "items": {"type": "object"}},
                "capacity": {"type": "number", "minimum": 1, "default": 10},
                "refill_per_sec": {"type": "number", "minimum": 0, "default": 5},
                "now_ts": {"type": "number"},
                "seen_keys": {"type": "array", "items": {"type": "string"}, "default": []},
                "max_process": {"type": "integer", "minimum": 1},
            },
            "required": ["tasks"],
        },
    },
    {
        "name": "check_rate_limit",
        "description": "Evaluate and update a token-bucket rate limiter state for a given cost.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tokens": {"type": "number"},
                "capacity": {"type": "number", "minimum": 1, "default": 5},
                "refill_per_sec": {"type": "number", "minimum": 0, "default": 1},
                "last_ts": {"type": "number"},
                "now_ts": {"type": "number"},
                "cost": {"type": "number", "minimum": 0, "default": 1},
            },
        },
    },
    {
        "name": "resume_checkpoint",
        "description": "Resume processing pending tasks from a previously exported checkpoint dictionary.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "checkpoint": {"type": "object"},
                "new_tasks": {"type": "array", "items": {"type": "object"}, "default": []},
                "now_ts": {"type": "number"},
                "max_process": {"type": "integer", "minimum": 1},
            },
            "required": ["checkpoint"],
        },
    },
]


def consume_token_bucket(
    tokens: float | None,
    capacity: float,
    refill_per_sec: float,
    last_ts: float | None,
    now_ts: float | None = None,
    cost: float = 1.0,
) -> dict[str, Any]:
    if capacity <= 0:
        raise ValueError("capacity must be positive")
    if refill_per_sec < 0:
        raise ValueError("refill_per_sec cannot be negative")
    if cost < 0:
        raise ValueError("cost cannot be negative")

    ref_now = float(now_ts) if now_ts is not None else time.time()
    prev_ts = float(last_ts) if last_ts is not None else ref_now
    elapsed = max(0.0, ref_now - prev_ts)
    cur_tokens = float(capacity) if tokens is None else float(tokens)
    refilled = min(float(capacity), cur_tokens + elapsed * float(refill_per_sec))

    if refilled >= cost:
        remaining = round(refilled - cost, 4)
        return {
            "allowed": True,
            "wait_seconds": 0.0,
            "bucket": {
                "tokens": remaining,
                "capacity": float(capacity),
                "refill_per_sec": float(refill_per_sec),
                "last_ts": ref_now,
            },
        }

    deficit = cost - refilled
    wait = (deficit / refill_per_sec) if refill_per_sec > 0 else -1.0
    return {
        "allowed": False,
        "wait_seconds": round(wait, 4) if wait >= 0 else None,
        "bucket": {
            "tokens": round(refilled, 4),
            "capacity": float(capacity),
            "refill_per_sec": float(refill_per_sec),
            "last_ts": ref_now,
        },
    }


def _default_worker(task: dict[str, Any]) -> Any:
    if task.get("simulate_error"):
        raise RuntimeError(str(task["simulate_error"]))
    return {"task_id": task.get("id"), "status": "completed", "payload": task.get("payload")}


def process_batch_queue(
    tasks: list[dict[str, Any]],
    capacity: float = 10.0,
    refill_per_sec: float = 5.0,
    now_ts: float | None = None,
    seen_keys: list[str] | None = None,
    bucket_state: dict[str, Any] | None = None,
    max_process: int | None = None,
    worker: Callable[[dict[str, Any]], Any] | None = None,
) -> dict[str, Any]:
    if not isinstance(tasks, list):
        raise ValueError("tasks must be a list")
    ref_now = float(now_ts) if now_ts is not None else time.time()
    seen = set(seen_keys or [])
    bucket = dict(
        bucket_state
        or {
            "tokens": float(capacity),
            "capacity": float(capacity),
            "refill_per_sec": float(refill_per_sec),
            "last_ts": ref_now,
        }
    )

    heap: list[tuple[int, int, dict[str, Any]]] = []
    for seq, raw in enumerate(tasks):
        task_id = str(raw.get("id", "")).strip()
        if not task_id:
            raise ValueError(f"Task at index {seq} requires a non-empty id")
        priority = int(raw.get("priority", 100))
        heapq.heappush(heap, (priority, seq, raw))

    fn = worker or _default_worker
    processed: list[dict[str, Any]] = []
    deduped: list[str] = []
    failed: list[dict[str, Any]] = []
    deferred: list[dict[str, Any]] = []
    rate_limited_count = 0

    t0 = time.perf_counter()
    while heap:
        _, _, task = heapq.heappop(heap)
        task_id = str(task["id"])
        idem_key = str(task.get("idempotency_key", task_id))
        if idem_key in seen:
            deduped.append(task_id)
            continue

        if max_process is not None and (len(processed) + len(failed)) >= max_process:
            deferred.append(task)
            continue

        cost = float(task.get("cost", 1.0))
        rl = consume_token_bucket(
            tokens=bucket["tokens"],
            capacity=bucket["capacity"],
            refill_per_sec=bucket["refill_per_sec"],
            last_ts=bucket["last_ts"],
            now_ts=ref_now,
            cost=cost,
        )
        bucket = rl["bucket"]
        if not rl["allowed"]:
            rate_limited_count += 1
            deferred.append(task)
            continue

        seen.add(idem_key)
        try:
            output = fn(task)
            processed.append({"id": task_id, "priority": int(task.get("priority", 100)), "output": output})
        except Exception as exc:  # noqa: BLE001
            failed.append({"id": task_id, "error": f"{type(exc).__name__}: {exc}"})

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
    attempted = len(processed) + len(failed)
    success_rate = round(len(processed) / attempted, 4) if attempted > 0 else 1.0
    checkpoint = {
        "seen_keys": sorted(seen),
        "bucket": bucket,
        "pending_tasks": deferred,
        "processed_ids": [p["id"] for p in processed],
    }
    metrics = {
        "input_count": len(tasks),
        "processed_count": len(processed),
        "failed_count": len(failed),
        "dedup_count": len(deduped),
        "rate_limited_count": rate_limited_count,
        "deferred_count": len(deferred),
        "success_rate": success_rate,
        "elapsed_ms": elapsed_ms,
    }
    return {
        "processed": processed,
        "failed": failed,
        "deduped": deduped,
        "deferred": deferred,
        "metrics": metrics,
        "checkpoint": checkpoint,
    }


def resume_from_checkpoint(
    checkpoint: dict[str, Any],
    new_tasks: list[dict[str, Any]] | None = None,
    now_ts: float | None = None,
    max_process: int | None = None,
) -> dict[str, Any]:
    if not isinstance(checkpoint, dict):
        raise ValueError("checkpoint must be a dict")
    pending = list(checkpoint.get("pending_tasks", []))
    combined = pending + list(new_tasks or [])
    bucket = checkpoint.get("bucket") or {}
    return process_batch_queue(
        tasks=combined,
        capacity=float(bucket.get("capacity", 10.0)),
        refill_per_sec=float(bucket.get("refill_per_sec", 5.0)),
        now_ts=now_ts,
        seen_keys=list(checkpoint.get("seen_keys", [])),
        bucket_state=bucket if bucket else None,
        max_process=max_process,
    )


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments or {}
    try:
        if tool_name == "process_batch":
            res = process_batch_queue(
                tasks=args.get("tasks", []),
                capacity=float(args.get("capacity", 10.0)),
                refill_per_sec=float(args.get("refill_per_sec", 5.0)),
                now_ts=args.get("now_ts"),
                seen_keys=args.get("seen_keys", []),
                max_process=args.get("max_process"),
            )
            return {"ok": True, "result": res}
        if tool_name == "check_rate_limit":
            res = consume_token_bucket(
                tokens=args.get("tokens"),
                capacity=float(args.get("capacity", 5.0)),
                refill_per_sec=float(args.get("refill_per_sec", 1.0)),
                last_ts=args.get("last_ts"),
                now_ts=args.get("now_ts"),
                cost=float(args.get("cost", 1.0)),
            )
            return {"ok": True, "result": res}
        if tool_name == "resume_checkpoint":
            res = resume_from_checkpoint(
                checkpoint=args.get("checkpoint", {}),
                new_tasks=args.get("new_tasks", []),
                now_ts=args.get("now_ts"),
                max_process=args.get("max_process"),
            )
            return {"ok": True, "result": res}
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    except (ValueError, TypeError, KeyError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Batch Queue Worker plugin CLI")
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
