"""Pure-stdlib webhook outage catch-up and dead-letter replay simulator."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-webhook-replay-sim"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "estimate_catchup_time",
        "description": "Estimate backlog catch-up recovery time and SLA compliance given drain and incoming rates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "backlog_size": {"type": "integer"},
                "rate_per_second": {"type": "number"},
                "incoming_per_second": {"type": "number"},
                "sla_seconds": {"type": "number"},
            },
            "required": ["backlog_size", "rate_per_second"],
        },
    },
    {
        "name": "simulate_replay_queue",
        "description": "Simulate dead-letter backlog replay with idempotency dedupe, partition ordering, and retries.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "rate_per_second": {"type": "number"},
                "max_attempts": {"type": "integer"},
                "base_backoff_seconds": {"type": "number"},
                "enforce_ordering": {"type": "boolean"},
                "partition_key": {"type": "string"},
                "dedupe_seen_keys": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["events"],
        },
    },
    {
        "name": "plan_backoff_schedule",
        "description": "Compute capped exponential retry backoff intervals and cumulative wait offsets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "max_attempts": {"type": "integer"},
                "base_seconds": {"type": "number"},
                "multiplier": {"type": "number"},
                "max_delay_seconds": {"type": "number"},
            },
        },
    },
    {
        "name": "detect_out_of_order",
        "description": "Audit a replayed event stream per partition for sequence gaps, duplicates, or inversions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
                "partition_key": {"type": "string"},
                "seq_key": {"type": "string"},
            },
            "required": ["events"],
        },
    },
    {
        "name": "compare_replay_strategies",
        "description": "Compare candidate replay drain rates against a target SLA and pick the minimal passing rate.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "backlog_size": {"type": "integer"},
                "rate_options": {"type": "array", "items": {"type": "number"}},
                "incoming_per_second": {"type": "number"},
                "sla_seconds": {"type": "number"},
            },
            "required": ["backlog_size", "rate_options"],
        },
    },
]


def estimate_catchup_time(
    backlog_size: int,
    rate_per_second: float,
    incoming_per_second: float = 0.0,
    sla_seconds: float = 300.0,
) -> dict[str, Any]:
    """Calculate analytical backlog drain duration and SLA compliance."""
    backlog = int(backlog_size)
    drain = float(rate_per_second)
    incoming = float(incoming_per_second)
    sla = float(sla_seconds)

    if backlog < 0:
        raise ValueError("backlog_size cannot be negative")
    if drain <= 0:
        raise ValueError("rate_per_second must be positive")
    if incoming < 0:
        raise ValueError("incoming_per_second cannot be negative")
    if sla <= 0:
        raise ValueError("sla_seconds must be positive")

    if backlog == 0:
        return {
            "backlog_size": 0,
            "rate_per_second": drain,
            "incoming_per_second": incoming,
            "net_drain_per_second": round(drain - incoming, 3),
            "stable": drain > incoming,
            "recovery_seconds": 0.0,
            "total_events_processed": 0,
            "sla_seconds": sla,
            "sla_met": True,
        }

    net_rate = drain - incoming
    if net_rate <= 0:
        return {
            "backlog_size": backlog,
            "rate_per_second": drain,
            "incoming_per_second": incoming,
            "net_drain_per_second": round(net_rate, 3),
            "stable": False,
            "recovery_seconds": None,
            "total_events_processed": None,
            "sla_seconds": sla,
            "sla_met": False,
        }

    recovery_sec = backlog / net_rate
    total_processed = int(round(drain * recovery_sec))
    return {
        "backlog_size": backlog,
        "rate_per_second": drain,
        "incoming_per_second": incoming,
        "net_drain_per_second": round(net_rate, 3),
        "stable": True,
        "recovery_seconds": round(recovery_sec, 2),
        "total_events_processed": total_processed,
        "sla_seconds": sla,
        "sla_met": recovery_sec <= sla,
    }


def plan_backoff_schedule(
    max_attempts: int = 5,
    base_seconds: float = 10.0,
    multiplier: float = 2.0,
    max_delay_seconds: float = 300.0,
) -> dict[str, Any]:
    """Compute capped exponential retry schedule."""
    attempts = int(max_attempts)
    base = float(base_seconds)
    mult = float(multiplier)
    cap = float(max_delay_seconds)
    if attempts < 1:
        raise ValueError("max_attempts must be >= 1")
    if base <= 0 or mult < 1.0 or cap <= 0:
        raise ValueError("base_seconds/max_delay_seconds must be positive and multiplier >= 1.0")

    schedule: list[dict[str, Any]] = []
    cumulative = 0.0
    for att in range(1, attempts + 1):
        wait = 0.0 if att == 1 else min(cap, base * (mult ** (att - 2)))
        cumulative += wait
        schedule.append({
            "attempt": att,
            "delay_seconds": round(wait, 2),
            "cumulative_seconds": round(cumulative, 2),
        })
    return {
        "max_attempts": attempts,
        "total_window_seconds": round(cumulative, 2),
        "schedule": schedule,
    }


def simulate_replay_queue(
    events: list[dict[str, Any]],
    rate_per_second: float = 5.0,
    max_attempts: int = 3,
    base_backoff_seconds: float = 10.0,
    enforce_ordering: bool = True,
    partition_key: str = "partition",
    dedupe_seen_keys: list[str] | None = None,
) -> dict[str, Any]:
    """Simulate webhook backlog replay with dedupe, ordering, rate cap, and retries."""
    if not isinstance(events, list):
        raise ValueError("events must be a list of event objects")
    rate = float(rate_per_second)
    if rate <= 0:
        raise ValueError("rate_per_second must be positive")
    if int(max_attempts) < 1:
        raise ValueError("max_attempts must be >= 1")

    seen_keys = {str(k) for k in (dedupe_seen_keys or [])}
    blocked_partitions: set[str] = set()
    trace: list[dict[str, Any]] = []
    counts = {"delivered": 0, "deduped": 0, "dlq": 0, "blocked_by_order": 0}
    step_interval = 1.0 / rate
    elapsed = 0.0
    max_retry_wait = 0.0

    for idx, ev in enumerate(events):
        if not isinstance(ev, dict):
            continue
        eid = str(ev.get("id", f"evt-{idx + 1}"))
        idem_key = str(ev.get("idempotency_key", eid))
        part = str(ev.get(partition_key, "default"))
        fail_times = int(ev.get("fail_times", 0))
        if ev.get("permanent_fail") is True:
            fail_times = int(max_attempts) + 1

        if enforce_ordering and part in blocked_partitions:
            counts["blocked_by_order"] += 1
            trace.append({"event_id": eid, "partition": part, "status": "blocked_by_order", "attempts": 0, "time_s": round(elapsed, 2)})
            continue

        if idem_key in seen_keys:
            counts["deduped"] += 1
            trace.append({"event_id": eid, "partition": part, "status": "deduped", "attempts": 0, "time_s": round(elapsed, 2)})
            continue

        attempts_used = min(int(max_attempts), fail_times + 1)
        elapsed += step_interval
        if fail_times >= int(max_attempts):
            counts["dlq"] += 1
            if enforce_ordering:
                blocked_partitions.add(part)
            sched = plan_backoff_schedule(int(max_attempts), base_backoff_seconds)
            max_retry_wait = max(max_retry_wait, sched["total_window_seconds"])
            trace.append({"event_id": eid, "partition": part, "status": "dlq", "attempts": int(max_attempts), "time_s": round(elapsed, 2)})
        else:
            seen_keys.add(idem_key)
            counts["delivered"] += 1
            if fail_times > 0:
                sched = plan_backoff_schedule(attempts_used, base_backoff_seconds)
                max_retry_wait = max(max_retry_wait, sched["total_window_seconds"])
            trace.append({"event_id": eid, "partition": part, "status": "delivered", "attempts": attempts_used, "time_s": round(elapsed, 2)})

    return {
        "total_events": len(events),
        "summary": counts,
        "blocked_partitions": sorted(blocked_partitions),
        "pacing_seconds": round(elapsed, 2),
        "estimated_total_recovery_seconds": round(elapsed + max_retry_wait, 2),
        "trace": trace,
    }


def detect_out_of_order(
    events: list[dict[str, Any]],
    partition_key: str = "partition",
    seq_key: str = "seq",
) -> dict[str, Any]:
    """Audit event sequences per partition for gaps, duplicates, and out-of-order jumps."""
    if not isinstance(events, list):
        raise ValueError("events must be a list of event objects")
    last_seq: dict[str, int] = {}
    seen_seqs: dict[str, set[int]] = {}
    anomalies: list[dict[str, Any]] = []

    for idx, ev in enumerate(events):
        if not isinstance(ev, dict) or seq_key not in ev:
            continue
        part = str(ev.get(partition_key, "default"))
        seq = int(ev[seq_key])
        eid = str(ev.get("id", f"evt-{idx + 1}"))
        seen = seen_seqs.setdefault(part, set())
        if seq in seen:
            anomalies.append({"kind": "duplicate_seq", "partition": part, "event_id": eid, "seq": seq})
        elif part in last_seq:
            prev = last_seq[part]
            if seq < prev:
                anomalies.append({"kind": "out_of_order", "partition": part, "event_id": eid, "seq": seq, "previous_seq": prev})
            elif seq > prev + 1:
                anomalies.append({"kind": "sequence_gap", "partition": part, "event_id": eid, "seq": seq, "expected_seq": prev + 1})
        seen.add(seq)
        if part not in last_seq or seq > last_seq[part]:
            last_seq[part] = seq

    return {
        "partitions_checked": len(seen_seqs),
        "anomaly_count": len(anomalies),
        "ordered": not anomalies,
        "anomalies": anomalies,
    }


def compare_replay_strategies(
    backlog_size: int,
    rate_options: list[float],
    incoming_per_second: float = 0.0,
    sla_seconds: float = 300.0,
) -> dict[str, Any]:
    """Compare candidate replay drain rates and select the lowest SLA-compliant option."""
    if not isinstance(rate_options, list) or not rate_options:
        raise ValueError("rate_options must be a non-empty list of positive numbers")
    results = [
        estimate_catchup_time(backlog_size, float(r), incoming_per_second, sla_seconds)
        for r in sorted(float(x) for x in rate_options)
    ]
    passing = [r for r in results if r["sla_met"]]
    recommended = passing[0]["rate_per_second"] if passing else None
    return {
        "backlog_size": int(backlog_size),
        "sla_seconds": float(sla_seconds),
        "recommended_min_rate": recommended,
        "options": results,
    }


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": "arguments must be an object"}
    try:
        if tool_name == "estimate_catchup_time":
            res = estimate_catchup_time(
                int(args["backlog_size"]),
                float(args["rate_per_second"]),
                float(args.get("incoming_per_second", 0.0)),
                float(args.get("sla_seconds", 300.0)),
            )
        elif tool_name == "simulate_replay_queue":
            res = simulate_replay_queue(
                args["events"],
                float(args.get("rate_per_second", 5.0)),
                int(args.get("max_attempts", 3)),
                float(args.get("base_backoff_seconds", 10.0)),
                bool(args.get("enforce_ordering", True)),
                str(args.get("partition_key", "partition")),
                args.get("dedupe_seen_keys"),
            )
        elif tool_name == "plan_backoff_schedule":
            res = plan_backoff_schedule(
                int(args.get("max_attempts", 5)),
                float(args.get("base_seconds", 10.0)),
                float(args.get("multiplier", 2.0)),
                float(args.get("max_delay_seconds", 300.0)),
            )
        elif tool_name == "detect_out_of_order":
            res = detect_out_of_order(
                args["events"],
                str(args.get("partition_key", "partition")),
                str(args.get("seq_key", "seq")),
            )
        elif tool_name == "compare_replay_strategies":
            res = compare_replay_strategies(
                int(args["backlog_size"]),
                args["rate_options"],
                float(args.get("incoming_per_second", 0.0)),
                float(args.get("sla_seconds", 300.0)),
            )
        else:
            return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": tool_name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Webhook outage replay simulator")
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
