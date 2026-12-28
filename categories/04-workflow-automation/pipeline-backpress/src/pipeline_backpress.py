"""Pure-stdlib reactive-streams demand and backpressure credit simulator."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-pipeline-backpress"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_credit_stream",
        "description": "Simulate a producer-consumer stream with bounded buffer and overflow policy.",
        "input_schema": {
            "type": "object",
            "required": ["trace", "buffer_capacity"],
            "properties": {
                "trace": {"type": "array"},
                "buffer_capacity": {"type": "integer"},
                "overflow_policy": {"type": "string"},
                "item_bytes": {"type": "integer"},
                "low_watermark_ratio": {"type": "number"},
                "high_watermark_ratio": {"type": "number"},
            },
        },
    },
    {
        "name": "compare_overflow_policies",
        "description": "Compare block, drop_newest, drop_oldest, and spill policies on one trace.",
        "input_schema": {
            "type": "object",
            "required": ["trace", "buffer_capacity"],
            "properties": {
                "trace": {"type": "array"},
                "buffer_capacity": {"type": "integer"},
                "item_bytes": {"type": "integer"},
            },
        },
    },
    {
        "name": "size_buffer_capacity",
        "description": "Compute required buffer slots and bytes to absorb a burst window.",
        "input_schema": {
            "type": "object",
            "required": ["produce_rate", "consume_rate", "burst_duration_sec"],
            "properties": {
                "produce_rate": {"type": "number"},
                "consume_rate": {"type": "number"},
                "burst_duration_sec": {"type": "number"},
                "item_bytes": {"type": "integer"},
                "safety_factor": {"type": "number"},
            },
        },
    },
    {
        "name": "simulate_multistage_pipe",
        "description": "Propagate backpressure across chained stages with distinct capacities.",
        "input_schema": {
            "type": "object",
            "required": ["stages", "incoming_items"],
            "properties": {
                "stages": {"type": "array"},
                "incoming_items": {"type": "integer"},
                "ticks": {"type": "integer"},
            },
        },
    },
    {
        "name": "audit_backpressure_policy",
        "description": "Audit buffering, watermark hysteresis, and overflow policy safety.",
        "input_schema": {
            "type": "object",
            "required": ["policy"],
            "properties": {
                "policy": {"type": "object"},
            },
        },
    },
]

_VALID_POLICIES = {"block", "drop_newest", "drop_oldest", "spill"}


def _validate_trace(trace: Any) -> list[tuple[int, int]]:
    if not isinstance(trace, list) or not trace:
        raise ValueError("trace must be a non-empty list")
    out: list[tuple[int, int]] = []
    for idx, raw in enumerate(trace):
        if not isinstance(raw, dict):
            raise ValueError(f"trace[{idx}] must be an object")
        prod = int(raw.get("produced", 0))
        cons = int(raw.get("consumed", 0))
        if prod < 0 or cons < 0:
            raise ValueError(f"trace[{idx}] values must be >= 0")
        out.append((prod, cons))
    return out


def simulate_credit_stream(args: dict[str, Any]) -> dict[str, Any]:
    """Run reactive request(n) credit simulation across burst/drain ticks."""
    trace = _validate_trace(args.get("trace"))
    capacity = int(args.get("buffer_capacity", 0))
    if capacity < 1:
        raise ValueError("buffer_capacity must be >= 1")
    policy = str(args.get("overflow_policy", "block")).lower()
    if policy not in _VALID_POLICIES:
        raise ValueError(f"overflow_policy must be one of {sorted(_VALID_POLICIES)}")
    item_bytes = max(1, int(args.get("item_bytes", 256)))
    low_ratio = float(args.get("low_watermark_ratio", 0.3))
    high_ratio = float(args.get("high_watermark_ratio", 0.8))
    if not (0.0 <= low_ratio < high_ratio <= 1.0):
        raise ValueError("require 0 <= low_watermark_ratio < high_watermark_ratio <= 1")

    buffer_depth = 0
    paused = False
    peak_depth = 0
    total_produced = 0
    total_consumed = 0
    total_dropped = 0
    total_spilled = 0
    total_blocked = 0
    pause_ticks = 0
    steps: list[dict[str, Any]] = []

    for tick_idx, (produced, consume_cap) in enumerate(trace):
        total_produced += produced
        accepted = produced
        dropped = 0
        spilled = 0
        blocked = 0

        if policy == "block":
            space = max(0, capacity - buffer_depth)
            if accepted > space:
                blocked = accepted - space
                accepted = space
                total_blocked += blocked
            buffer_depth += accepted
        elif policy == "drop_newest":
            space = max(0, capacity - buffer_depth)
            if accepted > space:
                dropped = accepted - space
                accepted = space
                total_dropped += dropped
            buffer_depth += accepted
        elif policy == "drop_oldest":
            buffer_depth += accepted
            if buffer_depth > capacity:
                dropped = buffer_depth - capacity
                buffer_depth = capacity
                total_dropped += dropped
        else:  # spill
            buffer_depth += accepted
            if buffer_depth > capacity:
                spilled = buffer_depth - capacity
                buffer_depth = capacity
                total_spilled += spilled

        peak_depth = max(peak_depth, buffer_depth)
        if not paused and buffer_depth >= capacity * high_ratio:
            paused = True
        if paused:
            pause_ticks += 1

        served = min(buffer_depth, consume_cap)
        buffer_depth -= served
        total_consumed += served

        if paused and buffer_depth <= capacity * low_ratio:
            paused = False

        steps.append(
            {
                "tick": tick_idx,
                "accepted": accepted,
                "served": served,
                "dropped": dropped,
                "spilled": spilled,
                "blocked": blocked,
                "buffer_after": buffer_depth,
                "paused": paused,
            }
        )

    return {
        "overflow_policy": policy,
        "buffer_capacity": capacity,
        "total_produced": total_produced,
        "total_consumed": total_consumed,
        "total_dropped": total_dropped,
        "total_spilled": total_spilled,
        "total_blocked": total_blocked,
        "final_buffer_depth": buffer_depth,
        "peak_buffer_depth": peak_depth,
        "peak_buffer_bytes": peak_depth * item_bytes,
        "pause_ticks": pause_ticks,
        "drop_rate": round(total_dropped / total_produced, 4) if total_produced else 0.0,
        "steps": steps,
    }


def compare_overflow_policies(args: dict[str, Any]) -> dict[str, Any]:
    """Compare all four overflow strategies on identical trace inputs."""
    policies: dict[str, dict[str, Any]] = {}
    for pol in ("block", "drop_newest", "drop_oldest", "spill"):
        res = simulate_credit_stream(
            {
                "trace": args.get("trace"),
                "buffer_capacity": args.get("buffer_capacity"),
                "overflow_policy": pol,
                "item_bytes": args.get("item_bytes", 256),
            }
        )
        policies[pol] = {
            k: res[k]
            for k in (
                "total_consumed",
                "total_dropped",
                "total_spilled",
                "total_blocked",
                "peak_buffer_bytes",
                "drop_rate",
                "pause_ticks",
            )
        }
    return {"policies": policies}


def size_buffer_capacity(args: dict[str, Any]) -> dict[str, Any]:
    """Compute required buffer slots to absorb a producer burst without drops."""
    prod = float(args.get("produce_rate", 0.0))
    cons = float(args.get("consume_rate", 0.0))
    burst_sec = float(args.get("burst_duration_sec", 0.0))
    item_bytes = max(1, int(args.get("item_bytes", 256)))
    safety = float(args.get("safety_factor", 1.2))
    if prod < 0.0 or cons <= 0.0 or burst_sec <= 0.0 or safety < 1.0:
        raise ValueError("require produce_rate >= 0, consume_rate > 0, burst_duration_sec > 0, safety_factor >= 1")

    net_rate = max(0.0, prod - cons)
    raw_slots = net_rate * burst_sec
    recommended_slots = max(1, int(math.ceil(raw_slots * safety))) if raw_slots > 0 else 1
    drain_sec = recommended_slots / cons if recommended_slots > 0 else 0.0
    return {
        "net_accumulation_rate": round(net_rate, 2),
        "raw_burst_slots": round(raw_slots, 2),
        "recommended_slots": recommended_slots,
        "recommended_bytes": recommended_slots * item_bytes,
        "estimated_drain_sec": round(drain_sec, 2),
    }


def simulate_multistage_pipe(args: dict[str, Any]) -> dict[str, Any]:
    """Simulate backpressure propagation across chained processing stages."""
    raw_stages = args.get("stages")
    if not isinstance(raw_stages, list) or not raw_stages:
        raise ValueError("stages must be a non-empty list")
    incoming = max(0, int(args.get("incoming_items", 0)))
    ticks = max(1, int(args.get("ticks", 10)))

    stages: list[dict[str, Any]] = []
    for idx, raw in enumerate(raw_stages):
        stages.append(
            {
                "name": str(raw.get("name", f"stage_{idx}")),
                "rate": max(1, int(raw.get("rate", 10))),
                "capacity": max(1, int(raw.get("capacity", 20))),
                "buffer": 0,
                "backpressure_events": 0,
            }
        )

    remaining_source = incoming
    emitted = 0
    for _ in range(ticks):
        # Move backward from sink toward source so downstream limits upstream.
        for idx in range(len(stages) - 1, -1, -1):
            st = stages[idx]
            can_send = min(st["buffer"], st["rate"])
            if idx == len(stages) - 1:
                st["buffer"] -= can_send
                emitted += can_send
            else:
                nxt = stages[idx + 1]
                space = max(0, nxt["capacity"] - nxt["buffer"])
                moved = min(can_send, space)
                if moved < can_send:
                    st["backpressure_events"] += 1
                st["buffer"] -= moved
                nxt["buffer"] += moved

        first = stages[0]
        space0 = max(0, first["capacity"] - first["buffer"])
        admitted = min(remaining_source, space0)
        if admitted < remaining_source and space0 == 0:
            first["backpressure_events"] += 1
        first["buffer"] += admitted
        remaining_source -= admitted

    return {
        "incoming_items": incoming,
        "emitted_items": emitted,
        "unadmitted_source": remaining_source,
        "in_flight_items": sum(s["buffer"] for s in stages),
        "bottleneck_stage": min(stages, key=lambda s: s["rate"])["name"],
        "stages": [
            {"name": s["name"], "rate": s["rate"], "final_buffer": s["buffer"], "backpressure_events": s["backpressure_events"]}
            for s in stages
        ],
    }


def audit_backpressure_policy(args: dict[str, Any]) -> dict[str, Any]:
    """Audit reactive-stream backpressure policy for memory and loss hazards."""
    policy = args.get("policy")
    if not isinstance(policy, dict):
        raise ValueError("policy must be an object")
    findings: list[dict[str, str]] = []
    score = 100

    if not policy.get("bounded_buffer", True):
        findings.append({"severity": "high", "issue": "unbounded_buffer", "detail": "unbounded queues risk OOM under slow consumers"})
        score -= 32
    overflow = str(policy.get("overflow_policy", "block")).lower()
    durable = bool(policy.get("durable_stream", False))
    if durable and overflow in {"drop_newest", "drop_oldest"}:
        findings.append({"severity": "high", "issue": "lossy_policy_on_durable", "detail": "drop policy silently loses durable stream records"})
        score -= 28
    low_wm = float(policy.get("low_watermark_ratio", 0.3))
    high_wm = float(policy.get("high_watermark_ratio", 0.8))
    if high_wm - low_wm < 0.1:
        findings.append({"severity": "medium", "issue": "narrow_hysteresis", "detail": "narrow watermark band causes pause/resume flapping"})
        score -= 15
    if not policy.get("dead_letter_on_drop", False) and overflow.startswith("drop"):
        findings.append({"severity": "low", "issue": "no_drop_dlq", "detail": "dropped items are not recorded in a dead-letter sink"})
        score -= 8

    score = max(0, score)
    grade = "pass" if score >= 80 else ("warn" if score >= 60 else "fail")
    return {"score": score, "grade": grade, "finding_count": len(findings), "findings": findings}


_DISPATCH = {
    "simulate_credit_stream": simulate_credit_stream,
    "compare_overflow_policies": compare_overflow_policies,
    "size_buffer_capacity": size_buffer_capacity,
    "simulate_multistage_pipe": simulate_multistage_pipe,
    "audit_backpressure_policy": audit_backpressure_policy,
}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a plugin tool call with uniform response envelope."""
    handler = _DISPATCH.get(tool_name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {tool_name}"}
    try:
        result = handler(arguments or {})
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(description=PLUGIN_ID)
    parser.add_argument("--list-tools", action="store_true")
    parser.add_argument("--tool", type=str)
    parser.add_argument("--args", type=str, default="{}")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2))
        return 0
    if not parsed.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    response = handle_tool(parsed.tool, payload)
    print(json.dumps(response, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
