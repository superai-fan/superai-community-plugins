"""API Quota & Capacity Tier Planner (superai-quota-tier-planner).

Pure Python 3.12 stdlib MCP plugin providing RPM/TPM/RPD queueing and throttle
simulation, cost-optimal tier mix selection, and batch-API discount estimation.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-quota-tier-planner"

DEFAULT_TIERS: list[dict[str, Any]] = [
    {
        "name": "tier_1_starter",
        "rpm": 60,
        "tpm": 120_000,
        "rpd": 10_000,
        "monthly_commit_usd": 0.0,
        "input_cost_per_1m": 3.0,
        "output_cost_per_1m": 12.0,
        "quality_score": 0.85,
        "p95_latency_ms": 1800,
    },
    {
        "name": "tier_2_growth",
        "rpm": 500,
        "tpm": 1_000_000,
        "rpd": 100_000,
        "monthly_commit_usd": 200.0,
        "input_cost_per_1m": 2.5,
        "output_cost_per_1m": 10.0,
        "quality_score": 0.90,
        "p95_latency_ms": 1200,
    },
    {
        "name": "tier_3_scale",
        "rpm": 2_000,
        "tpm": 4_000_000,
        "rpd": 500_000,
        "monthly_commit_usd": 800.0,
        "input_cost_per_1m": 2.0,
        "output_cost_per_1m": 8.0,
        "quality_score": 0.93,
        "p95_latency_ms": 900,
    },
    {
        "name": "tier_4_enterprise",
        "rpm": 10_000,
        "tpm": 20_000_000,
        "rpd": 5_000_000,
        "monthly_commit_usd": 3_000.0,
        "input_cost_per_1m": 1.6,
        "output_cost_per_1m": 6.4,
        "quality_score": 0.96,
        "p95_latency_ms": 650,
    },
]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_quota_queue",
        "description": (
            "Simulate minute-by-minute queueing and throttling across RPM, TPM, "
            "and RPD quotas for a given traffic series."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "minute_requests": {
                    "type": "array",
                    "items": {"type": "number"},
                    "description": "Incoming request counts per minute.",
                },
                "avg_tokens_per_request": {"type": "number", "exclusiveMinimum": 0},
                "rpm_limit": {"type": "number", "exclusiveMinimum": 0},
                "tpm_limit": {"type": "number", "exclusiveMinimum": 0},
                "rpd_limit": {"type": "number", "exclusiveMinimum": 0},
                "max_queue_wait_minutes": {"type": "integer", "minimum": 0, "default": 5},
                "burst_factor": {"type": "number", "minimum": 1.0, "default": 1.0},
            },
            "required": ["minute_requests", "avg_tokens_per_request", "rpm_limit", "tpm_limit"],
        },
    },
    {
        "name": "optimize_tier_mix",
        "description": (
            "Select the lowest-cost capacity tier or hybrid split meeting peak "
            "RPM/TPM, daily volume, latency SLA, and headroom targets."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "peak_rpm": {"type": "number", "minimum": 0},
                "peak_tpm": {"type": "number", "minimum": 0},
                "daily_requests": {"type": "number", "minimum": 0},
                "avg_input_tokens": {"type": "number", "minimum": 0},
                "avg_output_tokens": {"type": "number", "minimum": 0},
                "headroom_factor": {"type": "number", "minimum": 1.0, "default": 1.25},
                "min_quality_score": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.0},
                "max_p95_latency_ms": {"type": "number", "exclusiveMinimum": 0},
                "tiers": {"type": "array", "items": {"type": "object"}},
                "days_per_month": {"type": "integer", "minimum": 28, "maximum": 31, "default": 30},
            },
            "required": ["peak_rpm", "peak_tpm", "daily_requests", "avg_input_tokens", "avg_output_tokens"],
        },
    },
    {
        "name": "estimate_batch_savings",
        "description": (
            "Estimate monthly savings from routing deferrable traffic to a "
            "discounted batch API queue."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "monthly_requests": {"type": "number", "minimum": 0},
                "avg_input_tokens": {"type": "number", "minimum": 0},
                "avg_output_tokens": {"type": "number", "minimum": 0},
                "deferrable_ratio": {"type": "number", "minimum": 0, "maximum": 1},
                "input_cost_per_1m": {"type": "number", "minimum": 0},
                "output_cost_per_1m": {"type": "number", "minimum": 0},
                "batch_discount_rate": {"type": "number", "minimum": 0, "maximum": 0.9, "default": 0.5},
                "prompt_cache_hit_ratio": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.0},
                "cache_discount_rate": {"type": "number", "minimum": 0, "maximum": 0.95, "default": 0.5},
            },
            "required": [
                "monthly_requests",
                "avg_input_tokens",
                "avg_output_tokens",
                "deferrable_ratio",
                "input_cost_per_1m",
                "output_cost_per_1m",
            ],
        },
    },
    {
        "name": "build_capacity_plan",
        "description": (
            "Generate a unified capacity plan combining queue simulation, tier "
            "selection, and batch-API savings estimation."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "minute_requests": {"type": "array", "items": {"type": "number"}},
                "avg_input_tokens": {"type": "number", "minimum": 0},
                "avg_output_tokens": {"type": "number", "minimum": 0},
                "deferrable_ratio": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.3},
                "headroom_factor": {"type": "number", "minimum": 1.0, "default": 1.25},
                "batch_discount_rate": {"type": "number", "minimum": 0, "maximum": 0.9, "default": 0.5},
                "tiers": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["minute_requests", "avg_input_tokens", "avg_output_tokens"],
        },
    },
]


def _num(val: Any, name: str, minimum: float | None = None) -> float:
    try:
        out = float(val)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"'{name}' must be numeric.") from exc
    if math.isnan(out) or math.isinf(out):
        raise ValueError(f"'{name}' must be finite.")
    if minimum is not None and out < minimum:
        raise ValueError(f"'{name}' must be >= {minimum}.")
    return out


def _percentile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = (len(ordered) - 1) * q
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return ordered[lo]
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (idx - lo)


def simulate_quota_queue(
    minute_requests: list[float],
    avg_tokens_per_request: float,
    rpm_limit: float,
    tpm_limit: float,
    rpd_limit: float | None = None,
    max_queue_wait_minutes: int = 5,
    burst_factor: float = 1.0,
) -> dict[str, Any]:
    """Simulate minute-level queueing and throttling against RPM, TPM, and RPD."""
    if not isinstance(minute_requests, list) or not minute_requests:
        raise ValueError("'minute_requests' must be a non-empty list.")
    tok_per_req = _num(avg_tokens_per_request, "avg_tokens_per_request", 1e-6)
    rpm = _num(rpm_limit, "rpm_limit", 1e-6)
    tpm = _num(tpm_limit, "tpm_limit", 1e-6)
    if burst_factor < 1.0:
        raise ValueError("'burst_factor' must be >= 1.0.")
    if max_queue_wait_minutes < 0:
        raise ValueError("'max_queue_wait_minutes' must be >= 0.")

    rpd = _num(rpd_limit, "rpd_limit", 1e-6) if rpd_limit is not None else None
    effective_cap = min(rpm, tpm / tok_per_req)
    limiting_dimension = "rpm" if rpm <= (tpm / tok_per_req) else "tpm"

    # FIFO queue entries stored as [arrival_minute, request_count]
    queue: list[list[float]] = []
    wait_samples: list[float] = []
    total_incoming = 0.0
    total_served = 0.0
    total_dropped_timeout = 0.0
    total_dropped_rpd = 0.0
    throttled_minutes = 0
    peak_queue = 0.0
    rpd_remaining = rpd
    rpd_exhausted_minute: int | None = None

    for minute, raw_req in enumerate(minute_requests):
        incoming = _num(raw_req, f"minute_requests[{minute}]", 0.0) * burst_factor
        total_incoming += incoming
        if incoming > 0:
            queue.append([float(minute), incoming])

        # Expire requests waiting longer than max_queue_wait_minutes.
        retained: list[list[float]] = []
        for arrival, count in queue:
            if minute - arrival > max_queue_wait_minutes:
                total_dropped_timeout += count
            else:
                retained.append([arrival, count])
        queue = retained

        capacity = effective_cap
        if rpd_remaining is not None:
            if rpd_remaining <= 0:
                dropped_now = sum(c for _, c in queue)
                total_dropped_rpd += dropped_now
                queue = []
                capacity = 0.0
                if rpd_exhausted_minute is None:
                    rpd_exhausted_minute = minute
            else:
                capacity = min(capacity, rpd_remaining)

        served_this_minute = 0.0
        while queue and served_this_minute < capacity - 1e-9:
            arrival, count = queue[0]
            take = min(count, capacity - served_this_minute)
            served_this_minute += take
            wait_samples.extend([float(minute - arrival)] * max(1, min(20, int(round(take)))))
            if take >= count - 1e-9:
                queue.pop(0)
            else:
                queue[0][1] = count - take

        total_served += served_this_minute
        if rpd_remaining is not None:
            rpd_remaining = max(0.0, rpd_remaining - served_this_minute)
            if rpd_remaining <= 1e-9 and rpd_exhausted_minute is None:
                rpd_exhausted_minute = minute

        q_depth = sum(c for _, c in queue)
        if q_depth > 1e-9:
            throttled_minutes += 1
        if q_depth > peak_queue:
            peak_queue = q_depth

    backlog_remaining = sum(c for _, c in queue)
    drop_rate = (total_dropped_timeout + total_dropped_rpd) / total_incoming if total_incoming > 0 else 0.0
    rpm_util = (total_served / len(minute_requests)) / rpm if rpm > 0 else 0.0
    tpm_util = ((total_served * tok_per_req) / len(minute_requests)) / tpm if tpm > 0 else 0.0

    return {
        "plugin_id": PLUGIN_ID,
        "minutes_simulated": len(minute_requests),
        "limiting_dimension": limiting_dimension,
        "effective_rpm_cap": round(effective_cap, 2),
        "total_incoming_requests": round(total_incoming, 2),
        "total_served_requests": round(total_served, 2),
        "dropped_timeout_requests": round(total_dropped_timeout, 2),
        "dropped_rpd_requests": round(total_dropped_rpd, 2),
        "backlog_remaining": round(backlog_remaining, 2),
        "drop_rate": round(drop_rate, 4),
        "throttled_minutes": throttled_minutes,
        "peak_queue_depth": round(peak_queue, 2),
        "p50_wait_minutes": round(_percentile(wait_samples, 0.50), 2),
        "p95_wait_minutes": round(_percentile(wait_samples, 0.95), 2),
        "avg_rpm_utilization": round(rpm_util, 4),
        "avg_tpm_utilization": round(tpm_util, 4),
        "rpd_exhausted_at_minute": rpd_exhausted_minute,
    }


def _monthly_tier_cost(
    tier: dict[str, Any],
    monthly_requests: float,
    avg_in_tok: float,
    avg_out_tok: float,
) -> float:
    commit = _num(tier.get("monthly_commit_usd", 0.0), "monthly_commit_usd", 0.0)
    in_price = _num(tier.get("input_cost_per_1m", 0.0), "input_cost_per_1m", 0.0)
    out_price = _num(tier.get("output_cost_per_1m", 0.0), "output_cost_per_1m", 0.0)
    in_millions = (monthly_requests * avg_in_tok) / 1_000_000.0
    out_millions = (monthly_requests * avg_out_tok) / 1_000_000.0
    return commit + in_millions * in_price + out_millions * out_price


def optimize_tier_mix(
    peak_rpm: float,
    peak_tpm: float,
    daily_requests: float,
    avg_input_tokens: float,
    avg_output_tokens: float,
    headroom_factor: float = 1.25,
    min_quality_score: float = 0.0,
    max_p95_latency_ms: float | None = None,
    tiers: list[dict[str, Any]] | None = None,
    days_per_month: int = 30,
) -> dict[str, Any]:
    """Recommend the lowest-cost tier or hybrid two-tier split meeting constraints."""
    p_rpm = _num(peak_rpm, "peak_rpm", 0.0)
    p_tpm = _num(peak_tpm, "peak_tpm", 0.0)
    d_req = _num(daily_requests, "daily_requests", 0.0)
    avg_in = _num(avg_input_tokens, "avg_input_tokens", 0.0)
    avg_out = _num(avg_output_tokens, "avg_output_tokens", 0.0)
    if headroom_factor < 1.0:
        raise ValueError("'headroom_factor' must be >= 1.0.")

    catalog = tiers if tiers else DEFAULT_TIERS
    req_rpm = p_rpm * headroom_factor
    req_tpm = p_tpm * headroom_factor
    req_rpd = d_req * headroom_factor
    monthly_requests = d_req * days_per_month

    evaluated: list[dict[str, Any]] = []
    for tier in catalog:
        t_name = str(tier["name"])
        t_rpm = _num(tier["rpm"], f"{t_name}.rpm", 0.0)
        t_tpm = _num(tier["tpm"], f"{t_name}.tpm", 0.0)
        t_rpd = _num(tier.get("rpd", float("inf")), f"{t_name}.rpd", 0.0)
        quality = _num(tier.get("quality_score", 1.0), f"{t_name}.quality_score", 0.0)
        latency = _num(tier.get("p95_latency_ms", 1000.0), f"{t_name}.p95_latency_ms", 0.0)
        cost = _monthly_tier_cost(tier, monthly_requests, avg_in, avg_out)

        blockers: list[str] = []
        if t_rpm < req_rpm:
            blockers.append("rpm")
        if t_tpm < req_tpm:
            blockers.append("tpm")
        if t_rpd < req_rpd:
            blockers.append("rpd")
        if quality < min_quality_score:
            blockers.append("quality")
        if max_p95_latency_ms is not None and latency > max_p95_latency_ms:
            blockers.append("latency")

        evaluated.append(
            {
                "name": t_name,
                "feasible": len(blockers) == 0,
                "blockers": blockers,
                "monthly_cost_usd": round(cost, 2),
                "rpm_headroom_ratio": round(t_rpm / p_rpm, 2) if p_rpm > 0 else 999.0,
                "tpm_headroom_ratio": round(t_tpm / p_tpm, 2) if p_tpm > 0 else 999.0,
                "rpd_headroom_ratio": round(t_rpd / d_req, 2) if d_req > 0 else 999.0,
                "quality_score": quality,
                "p95_latency_ms": latency,
            }
        )

    feasible = [item for item in evaluated if item["feasible"]]
    feasible.sort(key=lambda item: item["monthly_cost_usd"])
    recommended = feasible[0] if feasible else None

    hybrid_suggestion: dict[str, Any] | None = None
    if len(catalog) >= 2:
        by_name = {str(t["name"]): t for t in catalog}
        eligible_quality = [
            t
            for t in catalog
            if _num(t.get("quality_score", 1.0), "quality_score", 0.0) >= min_quality_score
            and (max_p95_latency_ms is None or _num(t.get("p95_latency_ms", 1000.0), "p95_latency_ms", 0.0) <= max_p95_latency_ms)
        ]
        if len(eligible_quality) >= 2:
            eligible_quality.sort(key=lambda t: _num(t.get("input_cost_per_1m", 0.0), "input_cost_per_1m", 0.0))
            low_tier = eligible_quality[0]
            high_tier = eligible_quality[-1]
            if low_tier["name"] != high_tier["name"] and recommended is not None:
                best_split_cost = recommended["monthly_cost_usd"]
                best_ratio = 0.0
                for pct in range(10, 91, 10):
                    low_share = pct / 100.0
                    high_share = 1.0 - low_share
                    if (
                        _num(low_tier["rpm"], "rpm", 0.0) >= req_rpm * low_share
                        and _num(high_tier["rpm"], "rpm", 0.0) >= req_rpm * high_share
                        and _num(low_tier["tpm"], "tpm", 0.0) >= req_tpm * low_share
                        and _num(high_tier["tpm"], "tpm", 0.0) >= req_tpm * high_share
                    ):
                        combined_cost = _monthly_tier_cost(low_tier, monthly_requests * low_share, avg_in, avg_out) + _monthly_tier_cost(
                            high_tier, monthly_requests * high_share, avg_in, avg_out
                        )
                        if combined_cost < best_split_cost - 1.0:
                            best_split_cost = combined_cost
                            best_ratio = low_share
                if best_ratio > 0.0:
                    hybrid_suggestion = {
                        "primary_tier": high_tier["name"],
                        "primary_share": round(1.0 - best_ratio, 2),
                        "economy_tier": low_tier["name"],
                        "economy_share": round(best_ratio, 2),
                        "monthly_cost_usd": round(best_split_cost, 2),
                        "savings_vs_single_usd": round(recommended["monthly_cost_usd"] - best_split_cost, 2),
                    }
            del by_name

    return {
        "plugin_id": PLUGIN_ID,
        "required_with_headroom": {
            "rpm": round(req_rpm, 2),
            "tpm": round(req_tpm, 2),
            "rpd": round(req_rpd, 2),
        },
        "recommended_tier": recommended["name"] if recommended else None,
        "recommended_monthly_cost_usd": recommended["monthly_cost_usd"] if recommended else None,
        "hybrid_suggestion": hybrid_suggestion,
        "tiers_evaluated": evaluated,
    }


def estimate_batch_savings(
    monthly_requests: float,
    avg_input_tokens: float,
    avg_output_tokens: float,
    deferrable_ratio: float,
    input_cost_per_1m: float,
    output_cost_per_1m: float,
    batch_discount_rate: float = 0.5,
    prompt_cache_hit_ratio: float = 0.0,
    cache_discount_rate: float = 0.5,
) -> dict[str, Any]:
    """Calculate monthly savings from batch API routing and prompt caching."""
    m_req = _num(monthly_requests, "monthly_requests", 0.0)
    avg_in = _num(avg_input_tokens, "avg_input_tokens", 0.0)
    avg_out = _num(avg_output_tokens, "avg_output_tokens", 0.0)
    defer_ratio = _num(deferrable_ratio, "deferrable_ratio", 0.0)
    if defer_ratio > 1.0:
        raise ValueError("'deferrable_ratio' must be <= 1.0.")
    in_price = _num(input_cost_per_1m, "input_cost_per_1m", 0.0)
    out_price = _num(output_cost_per_1m, "output_cost_per_1m", 0.0)
    batch_disc = _num(batch_discount_rate, "batch_discount_rate", 0.0)
    cache_ratio = _num(prompt_cache_hit_ratio, "prompt_cache_hit_ratio", 0.0)
    cache_disc = _num(cache_discount_rate, "cache_discount_rate", 0.0)
    if not (0.0 <= batch_disc <= 0.9) or not (0.0 <= cache_ratio <= 1.0) or not (0.0 <= cache_disc <= 0.95):
        raise ValueError("Discount or cache ratio parameter is out of allowed bounds.")

    total_in_m = (m_req * avg_in) / 1_000_000.0
    total_out_m = (m_req * avg_out) / 1_000_000.0
    baseline_cost = total_in_m * in_price + total_out_m * out_price

    rt_share = 1.0 - defer_ratio
    rt_in_cost = total_in_m * rt_share * in_price * (1.0 - cache_ratio * cache_disc)
    rt_out_cost = total_out_m * rt_share * out_price
    batch_in_cost = total_in_m * defer_ratio * in_price * (1.0 - batch_disc) * (1.0 - cache_ratio * cache_disc)
    batch_out_cost = total_out_m * defer_ratio * out_price * (1.0 - batch_disc)

    optimized_cost = rt_in_cost + rt_out_cost + batch_in_cost + batch_out_cost
    monthly_savings = baseline_cost - optimized_cost
    savings_pct = (monthly_savings / baseline_cost * 100.0) if baseline_cost > 0 else 0.0
    total_tokens_m = total_in_m + total_out_m

    return {
        "plugin_id": PLUGIN_ID,
        "monthly_requests": round(m_req, 2),
        "realtime_requests": round(m_req * rt_share, 2),
        "batch_requests": round(m_req * defer_ratio, 2),
        "baseline_monthly_cost_usd": round(baseline_cost, 2),
        "optimized_monthly_cost_usd": round(optimized_cost, 2),
        "monthly_savings_usd": round(monthly_savings, 2),
        "annual_savings_usd": round(monthly_savings * 12.0, 2),
        "savings_pct": round(savings_pct, 2),
        "effective_blended_cost_per_1m_tokens": round(optimized_cost / total_tokens_m, 4) if total_tokens_m > 0 else 0.0,
    }


def build_capacity_plan(
    minute_requests: list[float],
    avg_input_tokens: float,
    avg_output_tokens: float,
    deferrable_ratio: float = 0.3,
    headroom_factor: float = 1.25,
    batch_discount_rate: float = 0.5,
    tiers: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build a unified capacity plan combining queue simulation, tiers, and batch savings."""
    if not minute_requests:
        raise ValueError("'minute_requests' must be non-empty.")
    avg_tok = _num(avg_input_tokens, "avg_input_tokens", 0.0) + _num(avg_output_tokens, "avg_output_tokens", 0.0)
    if avg_tok <= 0:
        raise ValueError("Combined avg input + output tokens must be > 0.")

    peak_rpm = max(_num(v, "minute_requests", 0.0) for v in minute_requests)
    peak_tpm = peak_rpm * avg_tok
    avg_rpm = sum(_num(v, "minute_requests", 0.0) for v in minute_requests) / len(minute_requests)
    daily_requests = avg_rpm * 1440.0

    catalog = tiers if tiers else DEFAULT_TIERS
    tier_plan = optimize_tier_mix(
        peak_rpm=peak_rpm,
        peak_tpm=peak_tpm,
        daily_requests=daily_requests,
        avg_input_tokens=avg_input_tokens,
        avg_output_tokens=avg_output_tokens,
        headroom_factor=headroom_factor,
        tiers=catalog,
    )
    selected_tier = next(
        (t for t in catalog if t["name"] == tier_plan["recommended_tier"]),
        catalog[-1],
    )
    sim = simulate_quota_queue(
        minute_requests=minute_requests,
        avg_tokens_per_request=avg_tok,
        rpm_limit=selected_tier["rpm"],
        tpm_limit=selected_tier["tpm"],
        rpd_limit=selected_tier.get("rpd"),
    )
    batch = estimate_batch_savings(
        monthly_requests=daily_requests * 30.0,
        avg_input_tokens=avg_input_tokens,
        avg_output_tokens=avg_output_tokens,
        deferrable_ratio=deferrable_ratio,
        input_cost_per_1m=selected_tier["input_cost_per_1m"],
        output_cost_per_1m=selected_tier["output_cost_per_1m"],
        batch_discount_rate=batch_discount_rate,
    )
    return {
        "plugin_id": PLUGIN_ID,
        "projected_peak_rpm": round(peak_rpm, 2),
        "projected_peak_tpm": round(peak_tpm, 2),
        "projected_daily_requests": round(daily_requests, 2),
        "tier_selection": tier_plan,
        "queue_simulation": sim,
        "batch_savings": batch,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "simulate_quota_queue":
        return simulate_quota_queue(
            minute_requests=args.get("minute_requests", []),
            avg_tokens_per_request=args.get("avg_tokens_per_request", 0),
            rpm_limit=args.get("rpm_limit", 0),
            tpm_limit=args.get("tpm_limit", 0),
            rpd_limit=args.get("rpd_limit"),
            max_queue_wait_minutes=int(args.get("max_queue_wait_minutes", 5)),
            burst_factor=float(args.get("burst_factor", 1.0)),
        )
    if name == "optimize_tier_mix":
        return optimize_tier_mix(
            peak_rpm=args.get("peak_rpm", 0),
            peak_tpm=args.get("peak_tpm", 0),
            daily_requests=args.get("daily_requests", 0),
            avg_input_tokens=args.get("avg_input_tokens", 0),
            avg_output_tokens=args.get("avg_output_tokens", 0),
            headroom_factor=float(args.get("headroom_factor", 1.25)),
            min_quality_score=float(args.get("min_quality_score", 0.0)),
            max_p95_latency_ms=args.get("max_p95_latency_ms"),
            tiers=args.get("tiers"),
            days_per_month=int(args.get("days_per_month", 30)),
        )
    if name == "estimate_batch_savings":
        return estimate_batch_savings(
            monthly_requests=args.get("monthly_requests", 0),
            avg_input_tokens=args.get("avg_input_tokens", 0),
            avg_output_tokens=args.get("avg_output_tokens", 0),
            deferrable_ratio=args.get("deferrable_ratio", 0),
            input_cost_per_1m=args.get("input_cost_per_1m", 0),
            output_cost_per_1m=args.get("output_cost_per_1m", 0),
            batch_discount_rate=float(args.get("batch_discount_rate", 0.5)),
            prompt_cache_hit_ratio=float(args.get("prompt_cache_hit_ratio", 0.0)),
            cache_discount_rate=float(args.get("cache_discount_rate", 0.5)),
        )
    if name == "build_capacity_plan":
        return build_capacity_plan(
            minute_requests=args.get("minute_requests", []),
            avg_input_tokens=args.get("avg_input_tokens", 0),
            avg_output_tokens=args.get("avg_output_tokens", 0),
            deferrable_ratio=float(args.get("deferrable_ratio", 0.3)),
            headroom_factor=float(args.get("headroom_factor", 1.25)),
            batch_discount_rate=float(args.get("batch_discount_rate", 0.5)),
            tiers=args.get("tiers"),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="API Quota & Capacity Tier Planner CLI")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specifications as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON string of tool arguments.")
    ns = parser.parse_args(argv)

    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not ns.tool:
        parser.error("Specify --list-tools or --tool <name>.")
    try:
        parsed_args = json.loads(ns.args)
        result = handle_tool_call(ns.tool, parsed_args)
    except (json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
