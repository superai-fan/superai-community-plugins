"""Pure-stdlib shared-pool vs partitioned-bulkhead isolation simulator."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-circuit-bulkhead"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_shared_pool",
        "description": "Simulate concurrent service workloads competing for one shared slot pool.",
        "input_schema": {
            "type": "object",
            "required": ["total_slots", "ticks"],
            "properties": {
                "total_slots": {"type": "integer"},
                "queue_limit": {"type": "integer"},
                "ticks": {"type": "array"},
                "slot_time_ms": {"type": "number"},
            },
        },
    },
    {
        "name": "simulate_bulkhead_pool",
        "description": "Simulate workloads isolated into dedicated per-service bulkhead pools.",
        "input_schema": {
            "type": "object",
            "required": ["allocations", "ticks"],
            "properties": {
                "allocations": {"type": "object"},
                "queue_limits": {"type": "object"},
                "ticks": {"type": "array"},
                "slot_time_ms": {"type": "number"},
                "shared_overflow_slots": {"type": "integer"},
            },
        },
    },
    {
        "name": "compare_isolation_modes",
        "description": "Compare shared pool against partitioned bulkheads on blast radius and utilization.",
        "input_schema": {
            "type": "object",
            "required": ["total_slots", "ticks"],
            "properties": {
                "total_slots": {"type": "integer"},
                "allocations": {"type": "object"},
                "ticks": {"type": "array"},
                "healthy_services": {"type": "array"},
                "degraded_services": {"type": "array"},
                "slot_time_ms": {"type": "number"},
            },
        },
    },
    {
        "name": "optimize_pool_splits",
        "description": "Compute weighted bulkhead slot allocations respecting floors and criticality.",
        "input_schema": {
            "type": "object",
            "required": ["total_slots", "services"],
            "properties": {
                "total_slots": {"type": "integer"},
                "services": {"type": "array"},
                "reserve_ratio": {"type": "number"},
            },
        },
    },
    {
        "name": "audit_bulkhead_policy",
        "description": "Audit bulkhead pool allocations and queue limits for isolation weaknesses.",
        "input_schema": {
            "type": "object",
            "required": ["total_slots", "allocations"],
            "properties": {
                "total_slots": {"type": "integer"},
                "allocations": {"type": "object"},
                "queue_limits": {"type": "object"},
                "critical_services": {"type": "array"},
            },
        },
    },
]


def _validate_ticks(ticks: Any) -> list[dict[str, Any]]:
    if not isinstance(ticks, list) or not ticks:
        raise ValueError("ticks must be a non-empty list")
    cleaned: list[dict[str, Any]] = []
    for idx, raw in enumerate(ticks):
        if not isinstance(raw, dict):
            raise ValueError(f"ticks[{idx}] must be an object")
        demands = raw.get("demands")
        if not isinstance(demands, dict) or not demands:
            raise ValueError(f"ticks[{idx}].demands must be a non-empty mapping")
        latencies = raw.get("service_latency_ms") or {}
        norm_demands: dict[str, int] = {}
        norm_lat: dict[str, float] = {}
        for svc, cnt in demands.items():
            name = str(svc)
            val = int(cnt)
            if val < 0:
                raise ValueError(f"ticks[{idx}].demands[{name}] must be >= 0")
            norm_demands[name] = val
            lat = float(latencies.get(name, 25.0))
            if lat <= 0.0:
                raise ValueError(f"ticks[{idx}].service_latency_ms[{name}] must be > 0")
            norm_lat[name] = lat
        cleaned.append({"tick": idx, "demands": norm_demands, "latencies": norm_lat})
    return cleaned


def _slot_demand(count: int, latency_ms: float, slot_time_ms: float) -> int:
    if count <= 0:
        return 0
    multiplier = max(1.0, latency_ms / slot_time_ms)
    return int(math.ceil(count * multiplier))


def _summarize_service_stats(
    stats: dict[str, dict[str, float]],
    total_capacity: float,
    total_used: float,
) -> dict[str, Any]:
    per_service: dict[str, dict[str, float]] = {}
    total_req = 0.0
    total_served = 0.0
    total_rejected = 0.0
    for svc in sorted(stats):
        entry = stats[svc]
        req = entry["demand"]
        served = entry["served"]
        rej = entry["rejected"]
        queued = entry["queued"]
        total_req += req
        total_served += served
        total_rejected += rej
        per_service[svc] = {
            "demand": int(req),
            "served": int(served),
            "queued": int(queued),
            "rejected": int(rej),
            "success_rate": round(served / req, 4) if req > 0 else 1.0,
            "reject_rate": round(rej / req, 4) if req > 0 else 0.0,
        }
    return {
        "total_demand": int(total_req),
        "total_served": int(total_served),
        "total_rejected": int(total_rejected),
        "overall_success_rate": round(total_served / total_req, 4) if total_req > 0 else 1.0,
        "utilization": round(total_used / total_capacity, 4) if total_capacity > 0 else 0.0,
        "per_service": per_service,
    }


def simulate_shared_pool(args: dict[str, Any]) -> dict[str, Any]:
    """Simulate a single shared pool where slow services consume excess slot-time."""
    total_slots = int(args.get("total_slots", 0))
    if total_slots <= 0:
        raise ValueError("total_slots must be > 0")
    queue_limit = max(0, int(args.get("queue_limit", 0)))
    slot_time_ms = float(args.get("slot_time_ms", 50.0))
    if slot_time_ms <= 0.0:
        raise ValueError("slot_time_ms must be > 0")
    ticks = _validate_ticks(args.get("ticks"))

    stats: dict[str, dict[str, float]] = {}
    used_sum = 0.0
    saturated_ticks = 0
    timeline: list[dict[str, Any]] = []

    for tick in ticks:
        weights: dict[str, float] = {}
        total_slot_need = 0.0
        for svc, req in tick["demands"].items():
            stats.setdefault(svc, {"demand": 0.0, "served": 0.0, "queued": 0.0, "rejected": 0.0})
            need = float(_slot_demand(req, tick["latencies"][svc], slot_time_ms))
            weights[svc] = need
            total_slot_need += need

        used = min(float(total_slots), total_slot_need)
        used_sum += used
        if total_slot_need > total_slots:
            saturated_ticks += 1

        tick_served: dict[str, int] = {}
        tick_rejected: dict[str, int] = {}
        queue_left = float(queue_limit)

        # Under contention, every service receives capacity proportional to occupied slot-time.
        for svc in sorted(tick["demands"]):
            req = tick["demands"][svc]
            need = weights[svc]
            lat_mult = max(1.0, tick["latencies"][svc] / slot_time_ms)
            if total_slot_need <= total_slots or total_slot_need <= 0.0:
                granted_slots = need
            else:
                granted_slots = total_slots * (need / total_slot_need)
            served = min(req, int(round(granted_slots / lat_mult)))
            overflow = max(0, req - served)
            queued = min(overflow, int(queue_left))
            queue_left -= queued
            rejected = overflow - queued

            stats[svc]["demand"] += req
            stats[svc]["served"] += served
            stats[svc]["queued"] += queued
            stats[svc]["rejected"] += rejected
            tick_served[svc] = served
            tick_rejected[svc] = rejected

        timeline.append(
            {
                "tick": tick["tick"],
                "slot_need": int(total_slot_need),
                "slots_used": round(used, 2),
                "saturated": total_slot_need > total_slots,
                "served": tick_served,
                "rejected": tick_rejected,
            }
        )

    summary = _summarize_service_stats(stats, float(total_slots * len(ticks)), used_sum)
    summary["mode"] = "shared_pool"
    summary["saturated_ticks"] = saturated_ticks
    summary["timeline"] = timeline
    return summary


def simulate_bulkhead_pool(args: dict[str, Any]) -> dict[str, Any]:
    """Simulate isolated per-service bulkhead pools with optional shared overflow."""
    allocations_raw = args.get("allocations")
    if not isinstance(allocations_raw, dict) or not allocations_raw:
        raise ValueError("allocations must be a non-empty mapping")
    allocations: dict[str, int] = {}
    for svc, val in allocations_raw.items():
        slots = int(val)
        if slots < 0:
            raise ValueError(f"allocations[{svc}] must be >= 0")
        allocations[str(svc)] = slots
    total_allocated = sum(allocations.values())
    overflow_slots = max(0, int(args.get("shared_overflow_slots", 0)))
    if total_allocated + overflow_slots <= 0:
        raise ValueError("total bulkhead capacity must be > 0")
    queue_limits = args.get("queue_limits") or {}
    slot_time_ms = float(args.get("slot_time_ms", 50.0))
    if slot_time_ms <= 0.0:
        raise ValueError("slot_time_ms must be > 0")
    ticks = _validate_ticks(args.get("ticks"))

    stats: dict[str, dict[str, float]] = {}
    used_sum = 0.0
    timeline: list[dict[str, Any]] = []

    for tick in ticks:
        overflow_left = float(overflow_slots)
        tick_used = 0.0
        tick_served: dict[str, int] = {}
        tick_rejected: dict[str, int] = {}

        for svc in sorted(tick["demands"]):
            req = tick["demands"][svc]
            stats.setdefault(svc, {"demand": 0.0, "served": 0.0, "queued": 0.0, "rejected": 0.0})
            lat_mult = max(1.0, tick["latencies"][svc] / slot_time_ms)
            need = float(_slot_demand(req, tick["latencies"][svc], slot_time_ms))
            dedicated = float(allocations.get(svc, 0))
            granted = min(need, dedicated)
            deficit = max(0.0, need - granted)
            if deficit > 0.0 and overflow_left > 0.0:
                borrowed = min(deficit, overflow_left)
                granted += borrowed
                overflow_left -= borrowed
            tick_used += granted
            served = min(req, int(round(granted / lat_mult)))
            rem = max(0, req - served)
            q_cap = max(0, int(queue_limits.get(svc, 0)))
            queued = min(rem, q_cap)
            rejected = rem - queued

            stats[svc]["demand"] += req
            stats[svc]["served"] += served
            stats[svc]["queued"] += queued
            stats[svc]["rejected"] += rejected
            tick_served[svc] = served
            tick_rejected[svc] = rejected

        used_sum += tick_used
        timeline.append(
            {
                "tick": tick["tick"],
                "slots_used": round(tick_used, 2),
                "overflow_used": round(float(overflow_slots) - overflow_left, 2),
                "served": tick_served,
                "rejected": tick_rejected,
            }
        )

    total_cap = float((total_allocated + overflow_slots) * len(ticks))
    summary = _summarize_service_stats(stats, total_cap, used_sum)
    summary["mode"] = "bulkhead"
    summary["allocations"] = allocations
    summary["shared_overflow_slots"] = overflow_slots
    summary["timeline"] = timeline
    return summary


def compare_isolation_modes(args: dict[str, Any]) -> dict[str, Any]:
    """Compare shared pool vs bulkhead isolation using blast-radius metrics."""
    total_slots = int(args.get("total_slots", 0))
    if total_slots <= 0:
        raise ValueError("total_slots must be > 0")
    ticks = _validate_ticks(args.get("ticks"))
    slot_time_ms = float(args.get("slot_time_ms", 50.0))

    services = sorted({svc for t in ticks for svc in t["demands"]})
    allocations = args.get("allocations")
    if allocations is None:
        base = max(1, total_slots // len(services))
        allocations = {svc: base for svc in services}
        remainder = max(0, total_slots - sum(allocations.values()))
        for idx in range(remainder):
            allocations[services[idx % len(services)]] += 1

    shared = simulate_shared_pool({"total_slots": total_slots, "ticks": ticks, "slot_time_ms": slot_time_ms})
    bulkhead = simulate_bulkhead_pool({"allocations": allocations, "ticks": ticks, "slot_time_ms": slot_time_ms})

    healthy = args.get("healthy_services")
    if healthy is None:
        degraded_set = set(args.get("degraded_services") or [])
        healthy = [s for s in services if s not in degraded_set]

    def _group_rate(res: dict[str, Any], names: list[str]) -> float:
        req = sum(res["per_service"][n]["demand"] for n in names if n in res["per_service"])
        served = sum(res["per_service"][n]["served"] for n in names if n in res["per_service"])
        return round(served / req, 4) if req > 0 else 1.0

    shared_healthy = _group_rate(shared, healthy)
    bulkhead_healthy = _group_rate(bulkhead, healthy)
    improvement = round(bulkhead_healthy - shared_healthy, 4)
    recommended = "bulkhead" if improvement >= 0.0 else "shared_pool"

    return {
        "recommended": recommended,
        "healthy_services": healthy,
        "shared_healthy_success_rate": shared_healthy,
        "bulkhead_healthy_success_rate": bulkhead_healthy,
        "blast_radius_improvement": improvement,
        "shared_utilization": shared["utilization"],
        "bulkhead_utilization": bulkhead["utilization"],
        "shared_summary": {k: v for k, v in shared.items() if k != "timeline"},
        "bulkhead_summary": {k: v for k, v in bulkhead.items() if k != "timeline"},
    }


def optimize_pool_splits(args: dict[str, Any]) -> dict[str, Any]:
    """Split total capacity across services respecting min floors and criticality."""
    total_slots = int(args.get("total_slots", 0))
    if total_slots <= 0:
        raise ValueError("total_slots must be > 0")
    services = args.get("services")
    if not isinstance(services, list) or not services:
        raise ValueError("services must be a non-empty list")
    reserve_ratio = float(args.get("reserve_ratio", 0.0))
    if not 0.0 <= reserve_ratio < 0.5:
        raise ValueError("reserve_ratio must be in [0.0, 0.5)")

    overflow_slots = int(math.floor(total_slots * reserve_ratio))
    distributable = total_slots - overflow_slots
    parsed: list[dict[str, Any]] = []
    min_sum = 0
    for raw in services:
        if not isinstance(raw, dict) or not raw.get("name"):
            raise ValueError("each service must include a non-empty name")
        min_slots = max(1, int(raw.get("min_slots", 1)))
        peak = max(0.1, float(raw.get("peak_demand", 1.0)))
        crit = max(0.1, float(raw.get("criticality", 1.0)))
        min_sum += min_slots
        parsed.append({"name": str(raw["name"]), "min_slots": min_slots, "weight": peak * crit})

    if min_sum > distributable:
        raise ValueError(f"sum of min_slots ({min_sum}) exceeds distributable slots ({distributable})")

    allocations = {s["name"]: s["min_slots"] for s in parsed}
    remaining = distributable - min_sum
    total_weight = sum(s["weight"] for s in parsed)
    if remaining > 0 and total_weight > 0:
        exact_shares = [(s["name"], remaining * (s["weight"] / total_weight)) for s in parsed]
        for name, share in exact_shares:
            allocations[name] += int(math.floor(share))
        leftover = distributable - sum(allocations.values())
        remainders = sorted(exact_shares, key=lambda x: -(x[1] - math.floor(x[1])))
        for idx in range(leftover):
            allocations[remainders[idx % len(remainders)][0]] += 1

    return {
        "total_slots": total_slots,
        "shared_overflow_slots": overflow_slots,
        "allocated_slots": sum(allocations.values()),
        "allocations": allocations,
    }


def audit_bulkhead_policy(args: dict[str, Any]) -> dict[str, Any]:
    """Audit bulkhead pool sizing and queue policies for isolation defects."""
    total_slots = int(args.get("total_slots", 0))
    if total_slots <= 0:
        raise ValueError("total_slots must be > 0")
    allocations = args.get("allocations")
    if not isinstance(allocations, dict) or not allocations:
        raise ValueError("allocations must be a non-empty mapping")
    queue_limits = args.get("queue_limits") or {}
    critical = [str(s) for s in (args.get("critical_services") or [])]

    findings: list[dict[str, str]] = []
    score = 100
    allocated_sum = sum(int(v) for v in allocations.values())

    if allocated_sum > total_slots:
        findings.append({"severity": "high", "issue": "overcommitted_pool", "detail": "sum of bulkheads exceeds total_slots"})
        score -= 35
    for svc, raw in sorted(allocations.items()):
        slots = int(raw)
        if slots <= 0:
            findings.append({"severity": "high", "issue": f"zero_slots:{svc}", "detail": f"{svc} has zero reserved slots"})
            score -= 25
        elif len(allocations) > 1 and slots / total_slots > 0.75:
            findings.append({"severity": "medium", "issue": f"dominant_bulkhead:{svc}", "detail": f"{svc} owns >75% of total pool"})
            score -= 18
        if int(queue_limits.get(svc, 0)) > slots * 10:
            findings.append({"severity": "medium", "issue": f"unbounded_queue_risk:{svc}", "detail": f"{svc} queue exceeds 10x slot capacity"})
            score -= 12

    for svc in critical:
        if svc not in allocations:
            findings.append({"severity": "high", "issue": f"unisolated_critical:{svc}", "detail": f"critical service {svc} missing dedicated bulkhead"})
            score -= 25

    score = max(0, score)
    grade = "pass" if score >= 80 else ("warn" if score >= 60 else "fail")
    return {"score": score, "grade": grade, "allocated_sum": allocated_sum, "finding_count": len(findings), "findings": findings}


_DISPATCH = {
    "simulate_shared_pool": simulate_shared_pool,
    "simulate_bulkhead_pool": simulate_bulkhead_pool,
    "compare_isolation_modes": compare_isolation_modes,
    "optimize_pool_splits": optimize_pool_splits,
    "audit_bulkhead_policy": audit_bulkhead_policy,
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
