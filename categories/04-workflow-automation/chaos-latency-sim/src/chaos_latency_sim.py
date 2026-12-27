"""Pure-stdlib heavy-tail network latency, loss, and hedged-request simulator."""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from typing import Any

PLUGIN_ID = "superai-chaos-latency-sim"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "sim_latency_trace",
        "description": "Generate seeded lognormal or Pareto latency samples with packet-loss penalties.",
        "input_schema": {
            "type": "object",
            "properties": {
                "samples": {"type": "integer"},
                "distribution": {"type": "string"},
                "median_ms": {"type": "number"},
                "sigma": {"type": "number"},
                "alpha": {"type": "number"},
                "loss_prob": {"type": "number"},
                "loss_penalty_ms": {"type": "number"},
                "seed": {"type": "integer"},
            },
        },
    },
    {
        "name": "sim_fanout_tail",
        "description": "Measure parallel fan-out tail amplification across N concurrent RPCs.",
        "input_schema": {
            "type": "object",
            "required": ["fanout"],
            "properties": {
                "fanout": {"type": "integer"},
                "samples": {"type": "integer"},
                "distribution": {"type": "string"},
                "median_ms": {"type": "number"},
                "sigma": {"type": "number"},
                "loss_prob": {"type": "number"},
                "seed": {"type": "integer"},
            },
        },
    },
    {
        "name": "sim_hedged_requests",
        "description": "Compare baseline vs hedged-request p50/p95/p99 latencies and extra load.",
        "input_schema": {
            "type": "object",
            "required": ["hedge_delay_ms"],
            "properties": {
                "samples": {"type": "integer"},
                "distribution": {"type": "string"},
                "median_ms": {"type": "number"},
                "sigma": {"type": "number"},
                "hedge_delay_ms": {"type": "number"},
                "loss_prob": {"type": "number"},
                "seed": {"type": "integer"},
            },
        },
    },
    {
        "name": "sweep_hedge_delays",
        "description": "Sweep candidate hedge delays to find best p99 under an extra-load ceiling.",
        "input_schema": {
            "type": "object",
            "required": ["hedge_delays_ms"],
            "properties": {
                "hedge_delays_ms": {"type": "array"},
                "max_extra_load_pct": {"type": "number"},
                "samples": {"type": "integer"},
                "median_ms": {"type": "number"},
                "sigma": {"type": "number"},
                "seed": {"type": "integer"},
            },
        },
    },
    {
        "name": "audit_chaos_profile",
        "description": "Audit observed tail-to-median ratio, loss rate, and hedge protection.",
        "input_schema": {
            "type": "object",
            "required": ["profile"],
            "properties": {
                "profile": {"type": "object"},
            },
        },
    },
]


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (pct / 100.0) * (len(ordered) - 1)
    low = int(math.floor(rank))
    high = int(math.ceil(rank))
    return ordered[low] + (ordered[high] - ordered[low]) * (rank - low)


def _sample_one(
    rng: random.Random,
    dist: str,
    median_ms: float,
    sigma: float,
    alpha: float,
    loss_prob: float,
    loss_penalty_ms: float,
) -> float:
    if dist == "lognormal":
        lat = rng.lognormvariate(math.log(max(0.1, median_ms)), sigma)
    elif dist == "pareto":
        # Shift so median matches median_ms.
        scale = median_ms / (2.0 ** (1.0 / max(1.05, alpha)))
        lat = scale * rng.paretovariate(max(1.05, alpha))
    else:
        raise ValueError("distribution must be lognormal or pareto")
    if loss_prob > 0.0 and rng.random() < loss_prob:
        lat += loss_penalty_ms
    return min(lat, median_ms * 100.0)


def _summarize(values: list[float]) -> dict[str, float]:
    p50 = _percentile(values, 50.0)
    p95 = _percentile(values, 95.0)
    p99 = _percentile(values, 99.0)
    return {
        "mean_ms": round(sum(values) / len(values), 2) if values else 0.0,
        "p50_ms": round(p50, 2),
        "p95_ms": round(p95, 2),
        "p99_ms": round(p99, 2),
        "max_ms": round(max(values), 2) if values else 0.0,
        "tail_ratio_p99_p50": round(p99 / p50, 2) if p50 > 0 else 0.0,
    }


def sim_latency_trace(args: dict[str, Any]) -> dict[str, Any]:
    """Sample heavy-tailed latency trace with optional packet loss penalty."""
    samples = max(1, int(args.get("samples", 200)))
    dist = str(args.get("distribution", "lognormal")).lower()
    median_ms = float(args.get("median_ms", 25.0))
    sigma = float(args.get("sigma", 0.7))
    alpha = float(args.get("alpha", 2.2))
    loss_prob = float(args.get("loss_prob", 0.01))
    loss_penalty_ms = float(args.get("loss_penalty_ms", 120.0))
    seed = int(args.get("seed", 42))
    if median_ms <= 0.0 or not 0.0 <= loss_prob <= 1.0:
        raise ValueError("require median_ms > 0 and loss_prob in [0, 1]")

    rng = random.Random(seed)
    vals = [_sample_one(rng, dist, median_ms, sigma, alpha, loss_prob, loss_penalty_ms) for _ in range(samples)]
    return {"distribution": dist, "samples": samples, "seed": seed, **_summarize(vals)}


def sim_fanout_tail(args: dict[str, Any]) -> dict[str, Any]:
    """Simulate parallel fan-out max latency amplification across N RPC calls."""
    fanout = int(args.get("fanout", 1))
    if fanout < 1:
        raise ValueError("fanout must be >= 1")
    samples = max(1, int(args.get("samples", 200)))
    dist = str(args.get("distribution", "lognormal")).lower()
    median_ms = float(args.get("median_ms", 25.0))
    sigma = float(args.get("sigma", 0.7))
    loss_prob = float(args.get("loss_prob", 0.01))
    seed = int(args.get("seed", 42))

    rng = random.Random(seed)
    single_vals: list[float] = []
    fanout_vals: list[float] = []
    for _ in range(samples):
        calls = [_sample_one(rng, dist, median_ms, sigma, 2.2, loss_prob, 120.0) for _ in range(fanout)]
        single_vals.append(calls[0])
        fanout_vals.append(max(calls))

    s_sum = _summarize(single_vals)
    f_sum = _summarize(fanout_vals)
    amp = round(f_sum["p95_ms"] / s_sum["p95_ms"], 2) if s_sum["p95_ms"] > 0 else 1.0
    return {"fanout": fanout, "single_call": s_sum, "fanout_max": f_sum, "p95_amplification_factor": amp}


def sim_hedged_requests(args: dict[str, Any]) -> dict[str, Any]:
    """Simulate hedged requests triggered after hedge_delay_ms."""
    hedge_delay = float(args.get("hedge_delay_ms", 0.0))
    if hedge_delay <= 0.0:
        raise ValueError("hedge_delay_ms must be > 0")
    samples = max(1, int(args.get("samples", 300)))
    dist = str(args.get("distribution", "lognormal")).lower()
    median_ms = float(args.get("median_ms", 25.0))
    sigma = float(args.get("sigma", 0.7))
    loss_prob = float(args.get("loss_prob", 0.01))
    seed = int(args.get("seed", 42))

    rng = random.Random(seed)
    base_lats: list[float] = []
    hedged_lats: list[float] = []
    hedges_sent = 0
    for _ in range(samples):
        first = _sample_one(rng, dist, median_ms, sigma, 2.2, loss_prob, 120.0)
        base_lats.append(first)
        if first > hedge_delay:
            hedges_sent += 1
            second = _sample_one(rng, dist, median_ms, sigma, 2.2, loss_prob, 120.0)
            hedged_lats.append(min(first, hedge_delay + second))
        else:
            hedged_lats.append(first)

    b_sum = _summarize(base_lats)
    h_sum = _summarize(hedged_lats)
    p99_red = round((1.0 - h_sum["p99_ms"] / b_sum["p99_ms"]) * 100.0, 2) if b_sum["p99_ms"] > 0 else 0.0
    extra_load = round((hedges_sent / samples) * 100.0, 2)
    return {
        "hedge_delay_ms": hedge_delay,
        "samples": samples,
        "hedges_sent": hedges_sent,
        "extra_load_pct": extra_load,
        "p99_reduction_pct": p99_red,
        "baseline": b_sum,
        "hedged": h_sum,
    }


def sweep_hedge_delays(args: dict[str, Any]) -> dict[str, Any]:
    """Evaluate hedge delay candidates and select best p99 within load cap."""
    delays = args.get("hedge_delays_ms")
    if not isinstance(delays, list) or not delays:
        raise ValueError("hedge_delays_ms must be a non-empty list")
    max_load = float(args.get("max_extra_load_pct", 15.0))
    rows: list[dict[str, Any]] = []
    for d in sorted({float(x) for x in delays}):
        res = sim_hedged_requests(
            {
                "hedge_delay_ms": d,
                "samples": args.get("samples", 250),
                "median_ms": args.get("median_ms", 25.0),
                "sigma": args.get("sigma", 0.7),
                "seed": args.get("seed", 42),
            }
        )
        rows.append(
            {
                "hedge_delay_ms": d,
                "hedged_p99_ms": res["hedged"]["p99_ms"],
                "p99_reduction_pct": res["p99_reduction_pct"],
                "extra_load_pct": res["extra_load_pct"],
                "eligible": res["extra_load_pct"] <= max_load,
            }
        )
    eligible = [r for r in rows if r["eligible"]]
    best = min(eligible, key=lambda r: r["hedged_p99_ms"]) if eligible else min(rows, key=lambda r: r["extra_load_pct"])
    return {"max_extra_load_pct": max_load, "recommended": best, "curve": rows}


def audit_chaos_profile(args: dict[str, Any]) -> dict[str, Any]:
    """Audit latency profile for extreme tail amplification and loss risks."""
    prof = args.get("profile")
    if not isinstance(prof, dict):
        raise ValueError("profile must be an object")
    findings: list[dict[str, str]] = []
    score = 100
    ratio = float(prof.get("tail_ratio_p99_p50", 1.0))
    loss = float(prof.get("loss_prob", 0.0))

    if ratio >= 8.0:
        findings.append({"severity": "high", "issue": "extreme_tail_ratio", "detail": f"p99/p50 ratio={ratio} indicates severe tail jitter"})
        score -= 28
    elif ratio >= 4.0:
        findings.append({"severity": "medium", "issue": "elevated_tail_ratio", "detail": f"p99/p50 ratio={ratio}"})
        score -= 14
    if loss >= 0.02:
        findings.append({"severity": "high", "issue": "high_packet_loss", "detail": f"loss_prob={loss} triggers frequent retry spikes"})
        score -= 26
    if ratio >= 4.0 and not prof.get("hedging_enabled", False):
        findings.append({"severity": "low", "issue": "no_hedging", "detail": "wide tail could benefit from hedged requests"})
        score -= 8

    score = max(0, score)
    grade = "pass" if score >= 80 else ("warn" if score >= 60 else "fail")
    return {"score": score, "grade": grade, "finding_count": len(findings), "findings": findings}


_DISPATCH = {
    "sim_latency_trace": sim_latency_trace,
    "sim_fanout_tail": sim_fanout_tail,
    "sim_hedged_requests": sim_hedged_requests,
    "sweep_hedge_delays": sweep_hedge_delays,
    "audit_chaos_profile": audit_chaos_profile,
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
