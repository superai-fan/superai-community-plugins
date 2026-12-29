"""Pure-stdlib Token-Bucket, Leaky-Bucket, and GCRA traffic-shaping simulator and comparator."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-rate-shaper-token"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_token_bucket",
        "description": "Simulate Token-Bucket shaping over arrival timestamps in milliseconds.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "arrivals_ms": {"type": "array", "items": {"type": "number"}},
                "rate_per_sec": {"type": "number", "minimum": 0.01},
                "burst": {"type": "number", "minimum": 1},
            },
            "required": ["arrivals_ms", "rate_per_sec", "burst"],
        },
    },
    {
        "name": "simulate_leaky_bucket",
        "description": "Simulate Leaky-Bucket constant-rate egress smoothing over arrival timestamps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "arrivals_ms": {"type": "array", "items": {"type": "number"}},
                "rate_per_sec": {"type": "number", "minimum": 0.01},
                "capacity": {"type": "integer", "minimum": 1},
            },
            "required": ["arrivals_ms", "rate_per_sec", "capacity"],
        },
    },
    {
        "name": "simulate_gcra",
        "description": "Simulate GCRA (Generic Cell Rate Algorithm) conformance over arrival timestamps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "arrivals_ms": {"type": "array", "items": {"type": "number"}},
                "emission_interval_ms": {"type": "number", "minimum": 0.1},
                "dvt_ms": {"type": "number", "minimum": 0},
            },
            "required": ["arrivals_ms", "emission_interval_ms"],
        },
    },
    {
        "name": "compare_shapers",
        "description": "Compare Token-Bucket, Leaky-Bucket, and GCRA on the same arrival trace.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "arrivals_ms": {"type": "array", "items": {"type": "number"}},
                "rate_per_sec": {"type": "number", "minimum": 0.01},
                "burst": {"type": "number", "minimum": 1},
            },
            "required": ["arrivals_ms", "rate_per_sec", "burst"],
        },
    },
    {
        "name": "audit_shaper_config",
        "description": "Audit traffic-shaper configuration for burst mismatch and latency risks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "config": {"type": "object"},
            },
            "required": ["config"],
        },
    },
]


def _normalize_arrivals(arrivals_ms: list[float]) -> list[float]:
    if not isinstance(arrivals_ms, list) or not arrivals_ms:
        raise ValueError("arrivals_ms must be a non-empty list of timestamps")
    vals = sorted(float(t) for t in arrivals_ms)
    return vals


def _smoothness_cv(departures_ms: list[float]) -> float:
    """Return coefficient of variation (std/mean) of inter-departure gaps (0 = perfectly smooth)."""
    if len(departures_ms) < 3:
        return 0.0
    gaps = [departures_ms[i] - departures_ms[i - 1] for i in range(1, len(departures_ms))]
    mean = sum(gaps) / len(gaps)
    if mean <= 0:
        return 0.0
    var = sum((g - mean) ** 2 for g in gaps) / len(gaps)
    return round(math.sqrt(var) / mean, 4)


def simulate_token_bucket(arrivals_ms: list[float], rate_per_sec: float, burst: float) -> dict[str, Any]:
    """Simulate Token-Bucket shaping over arrival timestamps."""
    if rate_per_sec <= 0 or burst < 1:
        raise ValueError("rate_per_sec must be > 0 and burst >= 1")
    arrivals = _normalize_arrivals(arrivals_ms)
    tokens = float(burst)
    last_t = arrivals[0]
    decisions: list[dict[str, Any]] = []
    departures: list[float] = []
    allowed = 0
    dropped = 0

    for t in arrivals:
        elapsed_sec = max(0.0, (t - last_t) / 1000.0)
        tokens = min(float(burst), tokens + elapsed_sec * rate_per_sec)
        last_t = t
        if tokens >= 1.0:
            tokens -= 1.0
            allowed += 1
            departures.append(t)
            decisions.append({"t_ms": round(t, 2), "allowed": True, "tokens_left": round(tokens, 3), "retry_after_ms": 0.0})
        else:
            dropped += 1
            wait_ms = ((1.0 - tokens) / rate_per_sec) * 1000.0
            decisions.append({"t_ms": round(t, 2), "allowed": False, "tokens_left": round(tokens, 3), "retry_after_ms": round(wait_ms, 2)})

    total = len(arrivals)
    return {
        "algorithm": "token_bucket",
        "total": total,
        "allowed_count": allowed,
        "dropped_count": dropped,
        "delayed_count": 0,
        "allow_rate": round(allowed / total, 4),
        "drop_rate": round(dropped / total, 4),
        "max_delay_ms": 0.0,
        "egress_cv": _smoothness_cv(departures),
        "decisions": decisions,
    }


def simulate_leaky_bucket(arrivals_ms: list[float], rate_per_sec: float, capacity: int) -> dict[str, Any]:
    """Simulate Leaky-Bucket constant-rate smoothing over arrival timestamps."""
    if rate_per_sec <= 0 or capacity < 1:
        raise ValueError("rate_per_sec must be > 0 and capacity >= 1")
    arrivals = _normalize_arrivals(arrivals_ms)
    interval_ms = 1000.0 / rate_per_sec
    next_emit = arrivals[0]
    decisions: list[dict[str, Any]] = []
    departures: list[float] = []
    allowed = 0
    delayed = 0
    dropped = 0
    delays: list[float] = []

    for t in arrivals:
        if next_emit <= t:
            emit_t = t
            delay = 0.0
            next_emit = t + interval_ms
            allowed += 1
            departures.append(emit_t)
            delays.append(delay)
            decisions.append({"t_ms": round(t, 2), "allowed": True, "emit_at_ms": round(emit_t, 2), "delay_ms": 0.0})
            continue
        pending_ahead = (next_emit - t) / interval_ms
        if pending_ahead < capacity:
            emit_t = next_emit
            delay = emit_t - t
            next_emit += interval_ms
            allowed += 1
            delayed += 1
            departures.append(emit_t)
            delays.append(delay)
            decisions.append({"t_ms": round(t, 2), "allowed": True, "emit_at_ms": round(emit_t, 2), "delay_ms": round(delay, 2)})
        else:
            dropped += 1
            decisions.append({"t_ms": round(t, 2), "allowed": False, "emit_at_ms": None, "delay_ms": None})

    total = len(arrivals)
    return {
        "algorithm": "leaky_bucket",
        "total": total,
        "allowed_count": allowed,
        "dropped_count": dropped,
        "delayed_count": delayed,
        "allow_rate": round(allowed / total, 4),
        "drop_rate": round(dropped / total, 4),
        "max_delay_ms": round(max(delays) if delays else 0.0, 2),
        "avg_delay_ms": round(sum(delays) / len(delays), 2) if delays else 0.0,
        "egress_cv": _smoothness_cv(departures),
        "decisions": decisions,
    }


def simulate_gcra(arrivals_ms: list[float], emission_interval_ms: float, dvt_ms: float = 0.0) -> dict[str, Any]:
    """Simulate Generic Cell Rate Algorithm (virtual scheduling form)."""
    if emission_interval_ms <= 0 or dvt_ms < 0:
        raise ValueError("emission_interval_ms must be > 0 and dvt_ms >= 0")
    arrivals = _normalize_arrivals(arrivals_ms)
    tat = arrivals[0]
    decisions: list[dict[str, Any]] = []
    departures: list[float] = []
    allowed = 0
    dropped = 0

    for t in arrivals:
        allow_at = tat - dvt_ms
        if t < allow_at:
            dropped += 1
            retry_ms = allow_at - t
            decisions.append({"t_ms": round(t, 2), "allowed": False, "tat_ms": round(tat, 2), "retry_after_ms": round(retry_ms, 2)})
        else:
            allowed += 1
            tat = max(tat, t) + emission_interval_ms
            departures.append(t)
            decisions.append({"t_ms": round(t, 2), "allowed": True, "tat_ms": round(tat, 2), "retry_after_ms": 0.0})

    total = len(arrivals)
    return {
        "algorithm": "gcra",
        "total": total,
        "allowed_count": allowed,
        "dropped_count": dropped,
        "delayed_count": 0,
        "allow_rate": round(allowed / total, 4),
        "drop_rate": round(dropped / total, 4),
        "max_delay_ms": 0.0,
        "egress_cv": _smoothness_cv(departures),
        "decisions": decisions,
    }


def compare_shapers(arrivals_ms: list[float], rate_per_sec: float, burst: float) -> dict[str, Any]:
    """Compare Token-Bucket, Leaky-Bucket, and GCRA on an identical arrival trace."""
    emission_ms = 1000.0 / rate_per_sec
    dvt_ms = max(0.0, (burst - 1.0) * emission_ms)
    tb = simulate_token_bucket(arrivals_ms, rate_per_sec, burst)
    lb = simulate_leaky_bucket(arrivals_ms, rate_per_sec, max(1, int(round(burst))))
    gc = simulate_gcra(arrivals_ms, emission_ms, dvt_ms)

    summary = [
        {"algorithm": r["algorithm"], "allowed": r["allowed_count"], "dropped": r["dropped_count"], "delayed": r["delayed_count"], "max_delay_ms": r["max_delay_ms"], "egress_cv": r["egress_cv"]}
        for r in (tb, lb, gc)
    ]
    smoothest = min(summary, key=lambda r: r["egress_cv"])["algorithm"]
    return {
        "total_arrivals": len(arrivals_ms),
        "smoothest_algorithm": smoothest,
        "results": summary,
    }


def audit_shaper_config(config: dict[str, Any]) -> dict[str, Any]:
    """Audit traffic-shaper config parameters for burst and latency risks."""
    if not isinstance(config, dict):
        raise ValueError("config must be an object")
    findings: list[dict[str, str]] = []
    score = 100

    def add(severity: str, code: str, message: str) -> None:
        nonlocal score
        score = max(0, score - (25 if severity == "high" else 12 if severity == "medium" else 5))
        findings.append({"severity": severity, "code": code, "message": message})

    rate = float(config.get("rate_per_sec", 0) or 0)
    burst = float(config.get("burst", 0) or 0)
    if rate <= 0:
        add("high", "invalid_rate", "rate_per_sec must be > 0.")
    if burst < 1:
        add("high", "invalid_burst", "burst/capacity must be >= 1.")
    elif rate > 0 and burst > rate * 30:
        add("medium", "excessive_burst", "burst exceeds 30 seconds of sustained rate and may shock downstreams.")
    if str(config.get("algorithm", "")) == "leaky_bucket" and rate > 0 and burst / rate > 10:
        add("medium", "high_queue_delay", "Leaky-bucket capacity implies >10s worst-case queue delay.")
    if str(config.get("algorithm", "")) == "gcra" and float(config.get("dvt_ms", 0)) == 0:
        add("low", "zero_dvt_strict", "dvt_ms=0 rejects even tiny network arrival jitter.")

    verdict = "pass" if score >= 85 else ("warn" if score >= 60 else "fail")
    return {"score": score, "verdict": verdict, "finding_count": len(findings), "findings": findings}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH/SuperAI tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "simulate_token_bucket":
            result = simulate_token_bucket(args["arrivals_ms"], float(args["rate_per_sec"]), float(args["burst"]))
        elif tool_name == "simulate_leaky_bucket":
            result = simulate_leaky_bucket(args["arrivals_ms"], float(args["rate_per_sec"]), int(args["capacity"]))
        elif tool_name == "simulate_gcra":
            result = simulate_gcra(args["arrivals_ms"], float(args["emission_interval_ms"]), float(args.get("dvt_ms", 0.0)))
        elif tool_name == "compare_shapers":
            result = compare_shapers(args["arrivals_ms"], float(args["rate_per_sec"]), float(args["burst"]))
        elif tool_name == "audit_shaper_config":
            result = audit_shaper_config(args["config"])
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": result}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Traffic-shaping algorithm comparator")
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
