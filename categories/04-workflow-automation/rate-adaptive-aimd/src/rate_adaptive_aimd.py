"""Pure-stdlib AIMD and Vegas-lite adaptive concurrency-limit controller simulator."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-rate-adaptive-aimd"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_aimd",
        "description": "Replay latency/error trace ticks through an AIMD concurrency controller.",
        "input_schema": {
            "type": "object",
            "required": ["trace"],
            "properties": {
                "trace": {"type": "array"},
                "initial_limit": {"type": "number"},
                "min_limit": {"type": "number"},
                "max_limit": {"type": "number"},
                "add_step": {"type": "number"},
                "backoff_factor": {"type": "number"},
                "latency_threshold_ms": {"type": "number"},
                "error_threshold": {"type": "number"},
                "slow_start_threshold": {"type": "number"},
                "cooldown_ticks": {"type": "integer"},
            },
        },
    },
    {
        "name": "simulate_vegas",
        "description": "Replay latency/error trace ticks through a Vegas-lite RTT gradient controller.",
        "input_schema": {
            "type": "object",
            "required": ["trace"],
            "properties": {
                "trace": {"type": "array"},
                "initial_limit": {"type": "number"},
                "min_limit": {"type": "number"},
                "max_limit": {"type": "number"},
                "alpha": {"type": "number"},
                "beta": {"type": "number"},
                "gamma": {"type": "number"},
                "increase_step": {"type": "number"},
                "decrease_step": {"type": "number"},
                "base_rtt_ms": {"type": "number"},
                "min_rtt_reset_ticks": {"type": "integer"},
            },
        },
    },
    {
        "name": "compare_controllers",
        "description": "Compare AIMD, Vegas-lite, and fixed concurrency limits on the same trace.",
        "input_schema": {
            "type": "object",
            "required": ["trace"],
            "properties": {
                "trace": {"type": "array"},
                "fixed_limit": {"type": "number"},
                "aimd_config": {"type": "object"},
                "vegas_config": {"type": "object"},
            },
        },
    },
    {
        "name": "tune_aimd_params",
        "description": "Sweep AIMD add_step and backoff_factor grids to rank stability vs throughput.",
        "input_schema": {
            "type": "object",
            "required": ["trace"],
            "properties": {
                "trace": {"type": "array"},
                "add_steps": {"type": "array"},
                "backoff_factors": {"type": "array"},
                "base_config": {"type": "object"},
                "max_drop_rate": {"type": "number"},
                "top_k": {"type": "integer"},
            },
        },
    },
    {
        "name": "audit_controller_config",
        "description": "Audit adaptive concurrency controller settings for stability and safety hazards.",
        "input_schema": {
            "type": "object",
            "required": ["config"],
            "properties": {
                "controller_type": {"type": "string"},
                "config": {"type": "object"},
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
    if low == high:
        return ordered[low]
    frac = rank - low
    return ordered[low] + (ordered[high] - ordered[low]) * frac


def _coeff_of_variation(values: list[float]) -> float:
    if len(values) < 2:
        return 0.0
    mean = sum(values) / len(values)
    if mean <= 0.0:
        return 0.0
    var = sum((v - mean) ** 2 for v in values) / len(values)
    return math.sqrt(var) / mean


def _normalize_trace(trace: Any) -> list[dict[str, float]]:
    if not isinstance(trace, list) or not trace:
        raise ValueError("trace must be a non-empty list of tick objects")
    normalized: list[dict[str, float]] = []
    for idx, raw in enumerate(trace):
        if not isinstance(raw, dict):
            raise ValueError(f"trace[{idx}] must be an object")
        rtt_ms = float(raw.get("rtt_ms", 0.0))
        offered = float(raw.get("offered", 0.0))
        error_rate = float(raw.get("error_rate", 0.0))
        if rtt_ms < 0.0:
            raise ValueError(f"trace[{idx}].rtt_ms must be >= 0")
        if offered < 0.0:
            raise ValueError(f"trace[{idx}].offered must be >= 0")
        if not 0.0 <= error_rate <= 1.0:
            raise ValueError(f"trace[{idx}].error_rate must be within [0, 1]")
        tick_id = raw.get("tick", idx)
        normalized.append(
            {
                "tick": float(tick_id),
                "rtt_ms": rtt_ms,
                "offered": offered,
                "error_rate": error_rate,
            }
        )
    return normalized


def _validate_bounds(initial_limit: float, min_limit: float, max_limit: float) -> tuple[float, float, float]:
    if min_limit <= 0.0:
        raise ValueError("min_limit must be > 0")
    if max_limit < min_limit:
        raise ValueError("max_limit must be >= min_limit")
    clamped = max(min_limit, min(max_limit, initial_limit))
    return clamped, min_limit, max_limit


def _effective_rtt(raw_rtt: float, offered: float, limit: float) -> float:
    if limit <= 0.0 or offered <= limit:
        return raw_rtt
    overload = (offered - limit) / limit
    return raw_rtt * (1.0 + 0.35 * min(overload, 3.0))


def _summarize_run(
    name: str,
    steps: list[dict[str, Any]],
    total_offered: float,
    total_accepted: float,
    total_dropped: float,
    total_errors: float,
) -> dict[str, Any]:
    limits = [float(s["limit_after"]) for s in steps]
    rtts = [float(s["effective_rtt_ms"]) for s in steps]
    drop_rate = total_dropped / total_offered if total_offered > 0.0 else 0.0
    error_ratio = total_errors / total_accepted if total_accepted > 0.0 else 0.0
    goodput = max(0.0, total_accepted - total_errors)
    cv = _coeff_of_variation(limits)
    p95_rtt = _percentile(rtts, 95.0)
    p50_rtt = _percentile(rtts, 50.0)
    stability_score = round(max(0.0, 100.0 - cv * 80.0 - drop_rate * 40.0 - error_ratio * 25.0), 2)
    return {
        "controller": name,
        "ticks": len(steps),
        "total_offered": round(total_offered, 2),
        "total_accepted": round(total_accepted, 2),
        "total_goodput": round(goodput, 2),
        "total_dropped": round(total_dropped, 2),
        "drop_rate": round(drop_rate, 4),
        "error_ratio": round(error_ratio, 4),
        "avg_limit": round(sum(limits) / len(limits), 3) if limits else 0.0,
        "min_limit_seen": round(min(limits), 3) if limits else 0.0,
        "max_limit_seen": round(max(limits), 3) if limits else 0.0,
        "limit_cv": round(cv, 4),
        "p50_rtt_ms": round(p50_rtt, 2),
        "p95_rtt_ms": round(p95_rtt, 2),
        "stability_score": stability_score,
    }


def simulate_aimd(args: dict[str, Any]) -> dict[str, Any]:
    """Run an AIMD adaptive concurrency-limit simulation over a trace."""
    ticks = _normalize_trace(args.get("trace"))
    min_limit = float(args.get("min_limit", 1.0))
    max_limit = float(args.get("max_limit", 100.0))
    initial = float(args.get("initial_limit", max(min_limit, min(max_limit, 10.0))))
    limit, min_limit, max_limit = _validate_bounds(initial, min_limit, max_limit)
    add_step = float(args.get("add_step", 1.0))
    backoff_factor = float(args.get("backoff_factor", 0.7))
    latency_threshold_ms = float(args.get("latency_threshold_ms", 150.0))
    error_threshold = float(args.get("error_threshold", 0.05))
    slow_start_threshold = float(args.get("slow_start_threshold", max_limit))
    cooldown_ticks = int(args.get("cooldown_ticks", 0))

    if add_step <= 0.0:
        raise ValueError("add_step must be > 0")
    if not 0.1 <= backoff_factor < 1.0:
        raise ValueError("backoff_factor must be in [0.1, 1.0)")
    if latency_threshold_ms <= 0.0:
        raise ValueError("latency_threshold_ms must be > 0")
    if not 0.0 <= error_threshold <= 1.0:
        raise ValueError("error_threshold must be in [0, 1]")
    if cooldown_ticks < 0:
        raise ValueError("cooldown_ticks must be >= 0")

    steps: list[dict[str, Any]] = []
    cooldown_left = 0
    backoff_count = 0
    probe_count = 0
    total_offered = 0.0
    total_accepted = 0.0
    total_dropped = 0.0
    total_errors = 0.0

    for item in ticks:
        limit_before = limit
        accepted = min(item["offered"], limit_before)
        dropped = max(0.0, item["offered"] - accepted)
        errors = accepted * item["error_rate"]
        eff_rtt = _effective_rtt(item["rtt_ms"], item["offered"], limit_before)

        total_offered += item["offered"]
        total_accepted += accepted
        total_dropped += dropped
        total_errors += errors

        congested = item["error_rate"] >= error_threshold or eff_rtt > latency_threshold_ms
        if congested:
            if cooldown_left == 0:
                limit = max(min_limit, limit_before * backoff_factor)
                slow_start_threshold = max(min_limit, limit)
                cooldown_left = cooldown_ticks
                backoff_count += 1
                action = "backoff"
            else:
                cooldown_left -= 1
                action = "cooldown_hold"
        else:
            if cooldown_left > 0:
                cooldown_left -= 1
            if item["offered"] >= limit_before * 0.5:
                if limit_before < slow_start_threshold:
                    delta = min(add_step * 2.0, slow_start_threshold - limit_before)
                    action = "slow_start_probe"
                else:
                    delta = add_step
                    action = "additive_increase"
                limit = min(max_limit, limit_before + max(delta, add_step))
                probe_count += 1
            else:
                action = "idle_hold"

        steps.append(
            {
                "tick": item["tick"],
                "action": action,
                "limit_before": round(limit_before, 3),
                "limit_after": round(limit, 3),
                "accepted": round(accepted, 2),
                "dropped": round(dropped, 2),
                "effective_rtt_ms": round(eff_rtt, 2),
                "error_rate": item["error_rate"],
            }
        )

    summary = _summarize_run(
        "aimd", steps, total_offered, total_accepted, total_dropped, total_errors
    )
    summary["backoff_count"] = backoff_count
    summary["probe_count"] = probe_count
    return {"summary": summary, "steps": steps}


def simulate_vegas(args: dict[str, Any]) -> dict[str, Any]:
    """Run a Vegas-lite RTT-gradient concurrency controller simulation."""
    ticks = _normalize_trace(args.get("trace"))
    min_limit = float(args.get("min_limit", 1.0))
    max_limit = float(args.get("max_limit", 100.0))
    initial = float(args.get("initial_limit", max(min_limit, min(max_limit, 10.0))))
    limit, min_limit, max_limit = _validate_bounds(initial, min_limit, max_limit)
    alpha = float(args.get("alpha", 3.0))
    beta = float(args.get("beta", 6.0))
    gamma = float(args.get("gamma", 1.0))
    increase_step = float(args.get("increase_step", 1.0))
    decrease_step = float(args.get("decrease_step", 1.0))
    reset_ticks = int(args.get("min_rtt_reset_ticks", 0))
    base_rtt = args.get("base_rtt_ms")
    min_rtt: float | None = float(base_rtt) if base_rtt is not None else None

    if alpha < 0.0 or beta < alpha:
        raise ValueError("alpha must be >= 0 and beta must be >= alpha")
    if increase_step <= 0.0 or decrease_step <= 0.0:
        raise ValueError("increase_step and decrease_step must be > 0")
    if gamma < 0.0:
        raise ValueError("gamma must be >= 0")

    steps: list[dict[str, Any]] = []
    ticks_since_reset = 0
    total_offered = 0.0
    total_accepted = 0.0
    total_dropped = 0.0
    total_errors = 0.0
    inc_count = 0
    dec_count = 0

    for item in ticks:
        limit_before = limit
        accepted = min(item["offered"], limit_before)
        dropped = max(0.0, item["offered"] - accepted)
        errors = accepted * item["error_rate"]
        eff_rtt = _effective_rtt(item["rtt_ms"], item["offered"], limit_before)

        total_offered += item["offered"]
        total_accepted += accepted
        total_dropped += dropped
        total_errors += errors

        if reset_ticks > 0 and ticks_since_reset >= reset_ticks:
            min_rtt = eff_rtt if eff_rtt > 0.0 else min_rtt
            ticks_since_reset = 0
        else:
            ticks_since_reset += 1

        if eff_rtt > 0.0 and (min_rtt is None or eff_rtt < min_rtt):
            min_rtt = eff_rtt

        queue_est = 0.0
        if min_rtt is not None and eff_rtt > 0.0:
            queue_est = limit_before * (1.0 - min_rtt / eff_rtt)

        if item["error_rate"] >= 0.15:
            limit = max(min_limit, limit_before - max(decrease_step, gamma * 2.0))
            dec_count += 1
            action = "error_decrease"
        elif queue_est > beta:
            limit = max(min_limit, limit_before - decrease_step)
            dec_count += 1
            action = "queue_decrease"
        elif queue_est < alpha:
            limit = min(max_limit, limit_before + increase_step)
            inc_count += 1
            action = "queue_increase"
        else:
            action = "steady_hold"

        steps.append(
            {
                "tick": item["tick"],
                "action": action,
                "limit_before": round(limit_before, 3),
                "limit_after": round(limit, 3),
                "min_rtt_ms": round(min_rtt or 0.0, 2),
                "effective_rtt_ms": round(eff_rtt, 2),
                "queue_est": round(queue_est, 3),
                "accepted": round(accepted, 2),
                "dropped": round(dropped, 2),
            }
        )

    summary = _summarize_run(
        "vegas_lite", steps, total_offered, total_accepted, total_dropped, total_errors
    )
    summary["increase_count"] = inc_count
    summary["decrease_count"] = dec_count
    return {"summary": summary, "steps": steps}


def _simulate_fixed(ticks: list[dict[str, float]], fixed_limit: float) -> dict[str, Any]:
    if fixed_limit <= 0.0:
        raise ValueError("fixed_limit must be > 0")
    steps: list[dict[str, Any]] = []
    total_offered = 0.0
    total_accepted = 0.0
    total_dropped = 0.0
    total_errors = 0.0
    for item in ticks:
        accepted = min(item["offered"], fixed_limit)
        dropped = max(0.0, item["offered"] - accepted)
        errors = accepted * item["error_rate"]
        eff_rtt = _effective_rtt(item["rtt_ms"], item["offered"], fixed_limit)
        total_offered += item["offered"]
        total_accepted += accepted
        total_dropped += dropped
        total_errors += errors
        steps.append(
            {
                "tick": item["tick"],
                "action": "fixed_hold",
                "limit_before": fixed_limit,
                "limit_after": fixed_limit,
                "accepted": round(accepted, 2),
                "dropped": round(dropped, 2),
                "effective_rtt_ms": round(eff_rtt, 2),
            }
        )
    return _summarize_run(
        "fixed", steps, total_offered, total_accepted, total_dropped, total_errors
    )


def compare_controllers(args: dict[str, Any]) -> dict[str, Any]:
    """Compare AIMD, Vegas-lite, and fixed limit controllers on one trace."""
    ticks = _normalize_trace(args.get("trace"))
    fixed_limit = float(args.get("fixed_limit", 10.0))
    aimd_cfg = dict(args.get("aimd_config") or {})
    vegas_cfg = dict(args.get("vegas_config") or {})
    aimd_cfg["trace"] = ticks
    vegas_cfg["trace"] = ticks

    aimd_res = simulate_aimd(aimd_cfg)["summary"]
    vegas_res = simulate_vegas(vegas_cfg)["summary"]
    fixed_res = _simulate_fixed(ticks, fixed_limit)

    candidates = [aimd_res, vegas_res, fixed_res]
    for item in candidates:
        goodput_norm = (
            item["total_goodput"] / item["total_offered"]
            if item["total_offered"] > 0.0
            else 1.0
        )
        item["composite_score"] = round(
            goodput_norm * 55.0 + (item["stability_score"] / 100.0) * 45.0, 2
        )

    ranked = sorted(candidates, key=lambda c: (-c["composite_score"], c["p95_rtt_ms"]))
    return {
        "recommended": ranked[0]["controller"],
        "ranking": [r["controller"] for r in ranked],
        "comparison": ranked,
    }


def tune_aimd_params(args: dict[str, Any]) -> dict[str, Any]:
    """Grid-search AIMD step and backoff candidates for the best trade-off."""
    ticks = _normalize_trace(args.get("trace"))
    add_steps = args.get("add_steps") or [0.5, 1.0, 2.0, 4.0]
    backoff_factors = args.get("backoff_factors") or [0.5, 0.65, 0.75, 0.85]
    base_cfg = dict(args.get("base_config") or {})
    max_drop_rate = float(args.get("max_drop_rate", 0.35))
    top_k = max(1, int(args.get("top_k", 5)))

    if not isinstance(add_steps, list) or not isinstance(backoff_factors, list):
        raise ValueError("add_steps and backoff_factors must be lists")

    results: list[dict[str, Any]] = []
    for step in add_steps:
        for factor in backoff_factors:
            cfg = dict(base_cfg)
            cfg["trace"] = ticks
            cfg["add_step"] = float(step)
            cfg["backoff_factor"] = float(factor)
            summary = simulate_aimd(cfg)["summary"]
            goodput_ratio = (
                summary["total_goodput"] / summary["total_offered"]
                if summary["total_offered"] > 0.0
                else 1.0
            )
            eligible = summary["drop_rate"] <= max_drop_rate
            score = round(goodput_ratio * 60.0 + (summary["stability_score"] / 100.0) * 40.0, 2)
            results.append(
                {
                    "add_step": float(step),
                    "backoff_factor": float(factor),
                    "eligible": eligible,
                    "score": score,
                    "drop_rate": summary["drop_rate"],
                    "total_goodput": summary["total_goodput"],
                    "stability_score": summary["stability_score"],
                    "limit_cv": summary["limit_cv"],
                    "backoff_count": summary["backoff_count"],
                }
            )

    results.sort(key=lambda r: (not r["eligible"], -r["score"], r["drop_rate"]))
    return {
        "evaluated": len(results),
        "best": results[0] if results else None,
        "top_candidates": results[:top_k],
    }


def audit_controller_config(args: dict[str, Any]) -> dict[str, Any]:
    """Audit an AIMD or Vegas-lite config dict for risk factors."""
    controller_type = str(args.get("controller_type", "aimd")).lower()
    cfg = args.get("config")
    if not isinstance(cfg, dict):
        raise ValueError("config must be an object")

    findings: list[dict[str, str]] = []
    score = 100
    min_limit = float(cfg.get("min_limit", 1.0))
    max_limit = float(cfg.get("max_limit", 100.0))
    initial = float(cfg.get("initial_limit", 10.0))

    if min_limit <= 0.0 or max_limit < min_limit:
        findings.append({"severity": "high", "issue": "invalid_bounds", "detail": "min_limit must be > 0 and <= max_limit"})
        score -= 35
    if initial < min_limit or initial > max_limit:
        findings.append({"severity": "medium", "issue": "initial_out_of_bounds", "detail": "initial_limit lies outside [min_limit, max_limit]"})
        score -= 12

    if controller_type == "aimd":
        backoff = float(cfg.get("backoff_factor", 0.7))
        add_step = float(cfg.get("add_step", 1.0))
        cooldown = int(cfg.get("cooldown_ticks", 0))
        if backoff < 0.3:
            findings.append({"severity": "high", "issue": "aggressive_backoff", "detail": "backoff_factor < 0.3 risks throughput collapse"})
            score -= 22
        elif backoff > 0.92:
            findings.append({"severity": "medium", "issue": "sluggish_backoff", "detail": "backoff_factor > 0.92 may fail to shed overload"})
            score -= 15
        if max_limit > 0 and add_step > max_limit * 0.25:
            findings.append({"severity": "medium", "issue": "oversized_add_step", "detail": "add_step exceeds 25% of max_limit"})
            score -= 14
        if cooldown == 0:
            findings.append({"severity": "low", "issue": "no_cooldown", "detail": "cooldown_ticks=0 can amplify rapid back-to-back drops"})
            score -= 8
    elif controller_type == "vegas":
        alpha = float(cfg.get("alpha", 3.0))
        beta = float(cfg.get("beta", 6.0))
        if beta <= alpha:
            findings.append({"severity": "high", "issue": "deadband_collapsed", "detail": "beta must exceed alpha to prevent constant oscillation"})
            score -= 30
        if int(cfg.get("min_rtt_reset_ticks", 0)) == 0:
            findings.append({"severity": "low", "issue": "stale_min_rtt_risk", "detail": "min_rtt never resets; topology shifts may skew queue estimate"})
            score -= 8
    else:
        raise ValueError(f"unsupported controller_type: {controller_type}")

    score = max(0, score)
    grade = "pass" if score >= 80 else ("warn" if score >= 60 else "fail")
    return {
        "controller_type": controller_type,
        "score": score,
        "grade": grade,
        "finding_count": len(findings),
        "findings": findings,
    }


_DISPATCH = {
    "simulate_aimd": simulate_aimd,
    "simulate_vegas": simulate_vegas,
    "compare_controllers": compare_controllers,
    "tune_aimd_params": tune_aimd_params,
    "audit_controller_config": audit_controller_config,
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
