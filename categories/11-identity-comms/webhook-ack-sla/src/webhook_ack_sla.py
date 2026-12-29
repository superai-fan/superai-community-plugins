"""Pure-stdlib webhook receiver ack-latency SLA and retry-storm auditor."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-webhook-ack-sla"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_ack_latency",
        "description": "Compute p50/p95/p99 ack latencies and timeout breach rates per webhook endpoint.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "samples": {"type": "array", "items": {"type": "object"}},
                "timeout_ms": {"type": "integer", "minimum": 1},
                "sla_p99_ms": {"type": "integer", "minimum": 1},
            },
            "required": ["samples"],
        },
    },
    {
        "name": "simulate_retry_storm",
        "description": "Simulate retry-amplified request volume across consecutive delivery rounds.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base_rate_per_sec": {"type": "number"},
                "timeout_rate": {"type": "number"},
                "max_retries": {"type": "integer", "minimum": 0, "maximum": 10},
                "rounds": {"type": "integer", "minimum": 1, "maximum": 20},
                "retry_success_factor": {"type": "number"},
            },
            "required": ["base_rate_per_sec", "timeout_rate"],
        },
    },
    {
        "name": "estimate_queue_offload",
        "description": "Compare synchronous webhook handling against fast async queue ack (202 Accepted).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "samples": {"type": "array", "items": {"type": "object"}},
                "timeout_ms": {"type": "integer", "minimum": 1},
                "enqueue_p99_ms": {"type": "number"},
            },
            "required": ["samples"],
        },
    },
    {
        "name": "predict_burst_drops",
        "description": "Predict queue overflow drops under surge arrival rate and finite worker capacity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "arrival_rate_per_sec": {"type": "number"},
                "service_rate_per_sec": {"type": "number"},
                "burst_duration_sec": {"type": "number"},
                "queue_capacity": {"type": "integer", "minimum": 1},
            },
            "required": ["arrival_rate_per_sec", "service_rate_per_sec", "burst_duration_sec", "queue_capacity"],
        },
    },
    {
        "name": "render_sla_markdown",
        "description": "Render a concise Markdown SLA scorecard covering endpoint latencies and offload gains.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "samples": {"type": "array", "items": {"type": "object"}},
                "timeout_ms": {"type": "integer", "minimum": 1},
                "sla_p99_ms": {"type": "integer", "minimum": 1},
                "title": {"type": "string"},
            },
            "required": ["samples"],
        },
    },
]


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = max(0, min(len(ordered) - 1, math.ceil((pct / 100.0) * len(ordered)) - 1))
    return round(ordered[idx], 2)


def _group_samples(samples: list[dict[str, Any]]) -> dict[str, list[float]]:
    if not isinstance(samples, list) or not samples:
        raise ValueError("samples must be a non-empty list")
    grouped: dict[str, list[float]] = {}
    for idx, row in enumerate(samples):
        if not isinstance(row, dict):
            raise ValueError(f"samples[{idx}] must be an object")
        ep = str(row.get("endpoint", "default")).strip() or "default"
        lat = float(row.get("latency_ms", 0.0))
        if lat < 0:
            raise ValueError(f"samples[{idx}] latency_ms cannot be negative")
        grouped.setdefault(ep, []).append(lat)
    return grouped


def audit_ack_latency(
    samples: list[dict[str, Any]],
    timeout_ms: int = 3000,
    sla_p99_ms: int = 1000,
) -> dict[str, Any]:
    """Audit endpoint ack latencies against sender timeout and p99 SLA targets."""
    if timeout_ms <= 0 or sla_p99_ms <= 0:
        raise ValueError("timeout_ms and sla_p99_ms must be positive")
    grouped = _group_samples(samples)

    endpoints: list[dict[str, Any]] = []
    breaching: list[str] = []
    for ep in sorted(grouped):
        lats = grouped[ep]
        p50 = _percentile(lats, 50.0)
        p95 = _percentile(lats, 95.0)
        p99 = _percentile(lats, 99.0)
        timeouts = sum(1 for x in lats if x > timeout_ms)
        timeout_pct = round((timeouts / len(lats)) * 100.0, 2)
        sla_ok = p99 <= sla_p99_ms and timeouts == 0
        if not sla_ok:
            breaching.append(ep)
        endpoints.append({
            "endpoint": ep,
            "count": len(lats),
            "p50_ms": p50,
            "p95_ms": p95,
            "p99_ms": p99,
            "max_ms": round(max(lats), 2),
            "timeout_count": timeouts,
            "timeout_pct": timeout_pct,
            "sla_compliant": sla_ok,
        })

    return {
        "timeout_ms": int(timeout_ms),
        "sla_p99_ms": int(sla_p99_ms),
        "endpoint_count": len(endpoints),
        "breaching_endpoints": breaching,
        "all_compliant": len(breaching) == 0,
        "endpoints": endpoints,
    }


def simulate_retry_storm(
    base_rate_per_sec: float,
    timeout_rate: float,
    max_retries: int = 4,
    rounds: int = 6,
    retry_success_factor: float = 1.0,
) -> dict[str, Any]:
    """Model retry-amplified load over consecutive delivery rounds."""
    base = float(base_rate_per_sec)
    t_rate = float(timeout_rate)
    if base <= 0:
        raise ValueError("base_rate_per_sec must be positive")
    if not (0.0 <= t_rate <= 1.0):
        raise ValueError("timeout_rate must be between 0 and 1")
    if retry_success_factor <= 0:
        raise ValueError("retry_success_factor must be positive")

    # Track pending retry queue depth by attempt index (1..max_retries)
    pending = [0.0] * max(0, int(max_retries))
    timeline: list[dict[str, Any]] = []
    peak_load = base

    for rnd in range(1, int(rounds) + 1):
        retry_load = sum(pending)
        total_load = base + retry_load
        peak_load = max(peak_load, total_load)
        eff_fail = min(1.0, t_rate * float(retry_success_factor))
        next_pending = [0.0] * len(pending)
        if len(pending) > 0:
            next_pending[0] = base * eff_fail
            for i in range(1, len(pending)):
                next_pending[i] = pending[i - 1] * eff_fail
        timeline.append({
            "round": rnd,
            "fresh_rps": round(base, 2),
            "retry_rps": round(retry_load, 2),
            "total_rps": round(total_load, 2),
            "amplification": round(total_load / base, 3),
        })
        pending = next_pending

    return {
        "base_rate_per_sec": base,
        "timeout_rate": t_rate,
        "peak_rps": round(peak_load, 2),
        "peak_amplification": round(peak_load / base, 3),
        "storm_risk": "critical" if peak_load / base >= 2.0 else ("elevated" if peak_load / base >= 1.35 else "low"),
        "timeline": timeline,
    }


def estimate_queue_offload(
    samples: list[dict[str, Any]],
    timeout_ms: int = 3000,
    enqueue_p99_ms: float = 25.0,
) -> dict[str, Any]:
    """Quantify timeout and p99 improvements from offloading sync handlers to a queue."""
    sync_audit = audit_ack_latency(samples, timeout_ms=timeout_ms)
    total_samples = len(samples)
    total_timeouts = sum(e["timeout_count"] for e in sync_audit["endpoints"])
    sync_timeout_pct = round((total_timeouts / total_samples) * 100.0, 2)
    worst_sync_p99 = max(e["p99_ms"] for e in sync_audit["endpoints"])
    gain_ms = round(max(0.0, worst_sync_p99 - float(enqueue_p99_ms)), 2)
    reduction_pct = round((gain_ms / worst_sync_p99) * 100.0, 2) if worst_sync_p99 > 0 else 0.0

    return {
        "sync_worst_p99_ms": worst_sync_p99,
        "async_enqueue_p99_ms": float(enqueue_p99_ms),
        "p99_latency_saved_ms": gain_ms,
        "p99_reduction_pct": reduction_pct,
        "sync_timeout_pct": sync_timeout_pct,
        "projected_async_timeout_pct": 0.0 if enqueue_p99_ms <= timeout_ms else sync_timeout_pct,
        "recommend_offload": bool(sync_audit["breaching_endpoints"]),
    }


def predict_burst_drops(
    arrival_rate_per_sec: float,
    service_rate_per_sec: float,
    burst_duration_sec: float,
    queue_capacity: int,
) -> dict[str, Any]:
    """Predict queue overflow and drop rate during a sustained arrival burst."""
    arr = float(arrival_rate_per_sec)
    svc = float(service_rate_per_sec)
    dur = float(burst_duration_sec)
    qcap = int(queue_capacity)
    if arr <= 0 or svc <= 0 or dur <= 0 or qcap <= 0:
        raise ValueError("All burst parameters must be positive")

    total_arrived = arr * dur
    net_excess_rate = max(0.0, arr - svc)
    backlog = net_excess_rate * dur
    dropped = max(0.0, backlog - qcap)
    accepted = total_arrived - dropped
    drop_pct = round((dropped / total_arrived) * 100.0, 2) if total_arrived > 0 else 0.0
    time_to_full = round(qcap / net_excess_rate, 2) if net_excess_rate > 0 else None

    return {
        "total_arrived": round(total_arrived, 1),
        "peak_backlog": round(min(backlog, qcap), 1),
        "dropped_events": round(dropped, 1),
        "accepted_events": round(accepted, 1),
        "drop_rate_pct": drop_pct,
        "time_to_overflow_sec": time_to_full,
        "will_overflow": dropped > 0,
    }


def render_sla_markdown(
    samples: list[dict[str, Any]],
    timeout_ms: int = 3000,
    sla_p99_ms: int = 1000,
    title: str = "Webhook Ack SLA Report",
) -> dict[str, Any]:
    """Render a concise Markdown SLA scorecard and async offload recommendation."""
    audit = audit_ack_latency(samples, timeout_ms=timeout_ms, sla_p99_ms=sla_p99_ms)
    offload = estimate_queue_offload(samples, timeout_ms=timeout_ms)
    lines = [
        f"# {title}",
        "",
        f"- Endpoints: {audit['endpoint_count']} | Breaching: {len(audit['breaching_endpoints'])} | Timeout: {timeout_ms}ms | SLA p99: {sla_p99_ms}ms",
        f"- Queue Offload p99 Reduction: {offload['p99_reduction_pct']}% ({offload['sync_worst_p99_ms']}ms -> {offload['async_enqueue_p99_ms']}ms)",
        "",
        "| Endpoint | Count | p50 (ms) | p95 (ms) | p99 (ms) | Timeout % | SLA |",
        "| --- | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for e in audit["endpoints"]:
        lines.append(
            f"| `{e['endpoint']}` | {e['count']} | {e['p50_ms']} | {e['p95_ms']} | {e['p99_ms']} | {e['timeout_pct']}% | {e['sla_compliant']} |"
        )
    return {"format": "markdown", "content": "\n".join(lines), "endpoint_count": audit["endpoint_count"]}


_HANDLERS = {
    "audit_ack_latency": audit_ack_latency,
    "simulate_retry_storm": simulate_retry_storm,
    "estimate_queue_offload": estimate_queue_offload,
    "predict_burst_drops": predict_burst_drops,
    "render_sla_markdown": render_sla_markdown,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a plugin tool call with structured ok/error envelopes."""
    if name not in _HANDLERS:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": f"Unknown tool: {name}"}
    try:
        payload = args if args is not None else {}
        if not isinstance(payload, dict):
            raise ValueError("Tool args must be a JSON object")
        result = _HANDLERS[name](**payload)
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}
    except (TypeError, ValueError, KeyError) as exc:
        return {"ok": False, "plugin_id": PLUGIN_ID, "tool": name, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Webhook ack-latency SLA and retry-storm auditor")
    parser.add_argument("--list-tools", action="store_true", help="Print available tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object arguments for the tool")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        parser.print_help(sys.stderr)
        return 2
    try:
        parsed = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "plugin_id": PLUGIN_ID, "tool": ns.tool, "error": f"Invalid JSON args: {exc}"}))
        return 2
    response = handle_tool(ns.tool, parsed)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
