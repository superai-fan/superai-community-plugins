"""Pure-stdlib transactional outbox and CDC relay simulator."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-outbox-relay-sim"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_outbox_relay",
        "description": "Simulate batch polling, cursor checkpoints, retries, and consumer lag percentiles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "poll_interval_ms": {"type": "number", "minimum": 1},
                "batch_size": {"type": "integer", "minimum": 1},
                "publish_ms_per_msg": {"type": "number", "minimum": 0},
                "max_retries": {"type": "integer", "minimum": 0},
                "retry_delay_ms": {"type": "number", "minimum": 0},
            },
            "required": ["events"],
        },
    },
    {
        "name": "sweep_batch_sizes",
        "description": "Compare relay throughput and p95 lag across candidate batch sizes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "batch_sizes": {"type": "array", "items": {"type": "integer"}},
                "poll_interval_ms": {"type": "number", "minimum": 1},
                "publish_ms_per_msg": {"type": "number", "minimum": 0},
            },
            "required": ["events"],
        },
    },
    {
        "name": "verify_partition_order",
        "description": "Verify strict per-partition monotonic sequence ordering in a delivery log.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "delivered": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["delivered"],
        },
    },
    {
        "name": "compute_cdc_lag_budget",
        "description": "Compute theoretical relay max RPS, utilization, and steady-state lag.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "write_rps": {"type": "number", "minimum": 0.1},
                "poll_interval_ms": {"type": "number", "minimum": 1},
                "batch_size": {"type": "integer", "minimum": 1},
                "publish_ms_per_msg": {"type": "number", "minimum": 0.01},
            },
            "required": ["write_rps", "poll_interval_ms", "batch_size", "publish_ms_per_msg"],
        },
    },
    {
        "name": "audit_outbox_policy",
        "description": "Audit an outbox relay configuration for checkpoint, DLQ, and polling risks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy": {"type": "object"},
            },
            "required": ["policy"],
        },
    },
]


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    pos = (len(sorted_vals) - 1) * (pct / 100.0)
    lo, hi = math.floor(pos), math.ceil(pos)
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def simulate_outbox_relay(
    events: list[dict[str, Any]],
    poll_interval_ms: float = 200.0,
    batch_size: int = 10,
    publish_ms_per_msg: float = 5.0,
    max_retries: int = 3,
    retry_delay_ms: float = 100.0,
) -> dict[str, Any]:
    """Simulate transactional outbox batch polling, cursor advancement, and lag."""
    if not isinstance(events, list) or not events:
        raise ValueError("events must be a non-empty list")
    if poll_interval_ms <= 0 or batch_size < 1 or publish_ms_per_msg < 0:
        raise ValueError("invalid polling/batch/publish parameters")

    norm = []
    for idx, ev in enumerate(events):
        norm.append({
            "seq": int(ev.get("seq", idx + 1)),
            "partition": str(ev.get("partition", "p0")),
            "created_at_ms": float(ev.get("created_at_ms", idx * 10.0)),
            "fail_count": int(ev.get("fail_count", 0)),
        })
    norm.sort(key=lambda e: (e["created_at_ms"], e["seq"]))

    cursor_seq = 0
    delivered: list[dict[str, Any]] = []
    dlq: list[dict[str, Any]] = []
    checkpoints: list[dict[str, Any]] = []
    lags: list[float] = []
    pending = list(norm)
    poll_t = norm[0]["created_at_ms"] + poll_interval_ms
    poll_count = 0

    for _ in range(len(norm) * 5 + 20):
        if not pending:
            break
        ready = [e for e in pending if e["created_at_ms"] <= poll_t]
        if not ready:
            poll_t = pending[0]["created_at_ms"] + poll_interval_ms
            continue
        batch = ready[:batch_size]
        poll_count += 1
        batch_t = poll_t
        for ev in batch:
            pending.remove(ev)
            attempts_needed = ev["fail_count"] + 1
            if attempts_needed > max_retries + 1:
                batch_t += (max_retries + 1) * publish_ms_per_msg + max_retries * retry_delay_ms
                dlq.append({"seq": ev["seq"], "partition": ev["partition"], "reason": "retries_exhausted"})
                cursor_seq = max(cursor_seq, ev["seq"])
                continue
            retry_overhead = ev["fail_count"] * retry_delay_ms
            batch_t += attempts_needed * publish_ms_per_msg + retry_overhead
            lag_ms = max(0.0, batch_t - ev["created_at_ms"])
            lags.append(lag_ms)
            cursor_seq = max(cursor_seq, ev["seq"])
            delivered.append({
                "seq": ev["seq"],
                "partition": ev["partition"],
                "published_at_ms": round(batch_t, 2),
                "lag_ms": round(lag_ms, 2),
                "attempts": attempts_needed,
            })
        checkpoints.append({"poll": poll_count, "at_ms": round(batch_t, 2), "cursor_seq": cursor_seq, "batch_len": len(batch)})
        poll_t = max(poll_t + poll_interval_ms, batch_t)

    lags.sort()
    order_check = verify_partition_order(delivered)
    return {
        "total_events": len(norm),
        "published_count": len(delivered),
        "dlq_count": len(dlq),
        "poll_count": poll_count,
        "final_cursor_seq": cursor_seq,
        "order_preserved": order_check["valid"],
        "lag_p50_ms": round(_percentile(lags, 50), 2),
        "lag_p95_ms": round(_percentile(lags, 95), 2),
        "lag_p99_ms": round(_percentile(lags, 99), 2),
        "checkpoints": checkpoints,
        "delivered": delivered,
        "dlq": dlq,
    }


def sweep_batch_sizes(
    events: list[dict[str, Any]],
    batch_sizes: list[int] | None = None,
    poll_interval_ms: float = 200.0,
    publish_ms_per_msg: float = 5.0,
) -> dict[str, Any]:
    """Compare relay poll overhead and p95 lag across batch sizes."""
    sizes = batch_sizes if batch_sizes else [1, 5, 10, 25, 50]
    rows: list[dict[str, Any]] = []
    for bs in sizes:
        res = simulate_outbox_relay(
            events,
            poll_interval_ms=poll_interval_ms,
            batch_size=int(bs),
            publish_ms_per_msg=publish_ms_per_msg,
        )
        rows.append({
            "batch_size": int(bs),
            "poll_count": res["poll_count"],
            "lag_p50_ms": res["lag_p50_ms"],
            "lag_p95_ms": res["lag_p95_ms"],
        })
    best = min(rows, key=lambda r: (r["lag_p95_ms"], r["poll_count"]))
    return {"optimal_batch_size": best["batch_size"], "results": rows}


def verify_partition_order(delivered: list[dict[str, Any]]) -> dict[str, Any]:
    """Check strict per-partition monotonic sequence ordering."""
    if not isinstance(delivered, list):
        raise ValueError("delivered must be a list of objects")
    last_seq: dict[str, int] = {}
    violations: list[dict[str, Any]] = []
    for idx, item in enumerate(delivered):
        part = str(item.get("partition", "p0"))
        seq = int(item.get("seq", idx + 1))
        if part in last_seq and seq <= last_seq[part]:
            violations.append({"index": idx, "partition": part, "seq": seq, "prev_seq": last_seq[part]})
        else:
            last_seq[part] = seq
    return {"valid": len(violations) == 0, "partition_count": len(last_seq), "violations": violations}


def compute_cdc_lag_budget(
    write_rps: float,
    poll_interval_ms: float,
    batch_size: int,
    publish_ms_per_msg: float,
) -> dict[str, Any]:
    """Compute theoretical max relay RPS and steady-state consumer lag."""
    if write_rps <= 0 or poll_interval_ms <= 0 or batch_size < 1 or publish_ms_per_msg <= 0:
        raise ValueError("all inputs must be positive")
    publish_rps_cap = 1000.0 / publish_ms_per_msg
    cycle_ms = poll_interval_ms + batch_size * publish_ms_per_msg
    poll_rps_cap = batch_size / (cycle_ms / 1000.0)
    effective_cap = min(publish_rps_cap, poll_rps_cap)
    util = write_rps / effective_cap
    bottleneck = "poll_interval" if poll_rps_cap < publish_rps_cap else "publish_latency"
    steady_lag_ms = (poll_interval_ms / 2.0) + (batch_size * publish_ms_per_msg / 2.0)
    return {
        "write_rps": round(write_rps, 2),
        "publish_rps_cap": round(publish_rps_cap, 2),
        "poll_cycle_rps_cap": round(poll_rps_cap, 2),
        "effective_max_rps": round(effective_cap, 2),
        "utilization": round(util, 4),
        "can_keep_up": write_rps < effective_cap,
        "bottleneck": bottleneck,
        "est_steady_lag_ms": round(steady_lag_ms, 2),
    }


def audit_outbox_policy(policy: dict[str, Any]) -> dict[str, Any]:
    """Audit outbox relay settings for durability and lag risks."""
    if not isinstance(policy, dict):
        raise ValueError("policy must be an object")
    findings: list[dict[str, str]] = []
    score = 100

    def add(severity: str, code: str, message: str) -> None:
        nonlocal score
        score = max(0, score - (25 if severity == "high" else 12 if severity == "medium" else 5))
        findings.append({"severity": severity, "code": code, "message": message})

    if not bool(policy.get("checkpoint_enabled", False)):
        add("high", "missing_checkpoint", "Persist monotonic cursor checkpoints after each published batch.")
    if not bool(policy.get("dlq_enabled", False)):
        add("high", "missing_dlq", "Configure a dead-letter queue so poison outbox rows do not stall relay.")
    if float(policy.get("poll_interval_ms", 0)) > 5000:
        add("medium", "slow_poll_interval", "poll_interval_ms > 5000ms increases consumer lag.")
    if not bool(policy.get("preserve_partition_order", False)):
        add("medium", "no_partition_ordering", "Key relay dispatches by partition ID to preserve ordering.")
    if not bool(policy.get("idempotent_consumer", False)):
        add("low", "consumer_not_idempotent", "At-least-once relay requires idempotent downstream consumers.")

    verdict = "pass" if score >= 85 else ("warn" if score >= 60 else "fail")
    return {"score": score, "verdict": verdict, "finding_count": len(findings), "findings": findings}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "simulate_outbox_relay":
            result = simulate_outbox_relay(
                args["events"],
                float(args.get("poll_interval_ms", 200.0)),
                int(args.get("batch_size", 10)),
                float(args.get("publish_ms_per_msg", 5.0)),
                int(args.get("max_retries", 3)),
                float(args.get("retry_delay_ms", 100.0)),
            )
        elif tool_name == "sweep_batch_sizes":
            result = sweep_batch_sizes(
                args["events"],
                args.get("batch_sizes"),
                float(args.get("poll_interval_ms", 200.0)),
                float(args.get("publish_ms_per_msg", 5.0)),
            )
        elif tool_name == "verify_partition_order":
            result = verify_partition_order(args["delivered"])
        elif tool_name == "compute_cdc_lag_budget":
            result = compute_cdc_lag_budget(
                float(args["write_rps"]),
                float(args["poll_interval_ms"]),
                int(args["batch_size"]),
                float(args["publish_ms_per_msg"]),
            )
        elif tool_name == "audit_outbox_policy":
            result = audit_outbox_policy(args["policy"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Transactional outbox and CDC relay simulator")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
