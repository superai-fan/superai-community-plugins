"""Sync vs Batch LLM Pricing Simulator (superai-batch-pricing-sim).

Pure Python 3.12 stdlib MCP plugin comparing realtime, cached, off-peak, and
batch LLM inference pricing tiers with SLA trade-off matrices and break-even
workload splitting.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-batch-pricing-sim"

DEFAULT_MODE_PROFILES: dict[str, dict[str, Any]] = {
    "realtime": {"multiplier": 1.0, "uses_cache": False, "turnaround_hours": 0.01, "description": "Synchronous API"},
    "realtime_cached": {"multiplier": 1.0, "uses_cache": True, "turnaround_hours": 0.01, "description": "Sync with prompt cache"},
    "off_peak": {"multiplier": 0.65, "uses_cache": True, "turnaround_hours": 6.0, "description": "Off-peak queued window"},
    "batch": {"multiplier": 0.50, "uses_cache": False, "turnaround_hours": 24.0, "description": "24h async batch API"},
    "batch_cached": {"multiplier": 0.50, "uses_cache": True, "turnaround_hours": 24.0, "description": "Async batch + prefix cache"},
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compare_pricing_modes",
        "description": (
            "Compare monthly and annual inference costs across realtime, cached, "
            "off-peak, batch, and batch-cached pricing tiers."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "monthly_requests": {"type": "number", "minimum": 0},
                "avg_input_tokens": {"type": "number", "minimum": 0},
                "avg_output_tokens": {"type": "number", "minimum": 0},
                "input_cost_per_1m": {"type": "number", "minimum": 0},
                "output_cost_per_1m": {"type": "number", "minimum": 0},
                "cache_hit_ratio": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.0},
                "cache_read_multiplier": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.1},
                "batch_discount_rate": {"type": "number", "minimum": 0, "maximum": 0.9, "default": 0.5},
                "off_peak_discount_rate": {"type": "number", "minimum": 0, "maximum": 0.9, "default": 0.35},
            },
            "required": [
                "monthly_requests",
                "avg_input_tokens",
                "avg_output_tokens",
                "input_cost_per_1m",
                "output_cost_per_1m",
            ],
        },
    },
    {
        "name": "build_sla_tradeoff_matrix",
        "description": (
            "Map workloads with distinct latency SLA deadlines to the cheapest "
            "compliant pricing tier and compute aggregate optimized spend."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "workloads": {"type": "array", "items": {"type": "object"}},
                "input_cost_per_1m": {"type": "number", "minimum": 0},
                "output_cost_per_1m": {"type": "number", "minimum": 0},
                "cache_hit_ratio": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.3},
                "cache_read_multiplier": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.1},
                "batch_discount_rate": {"type": "number", "minimum": 0, "maximum": 0.9, "default": 0.5},
                "off_peak_discount_rate": {"type": "number", "minimum": 0, "maximum": 0.9, "default": 0.35},
            },
            "required": ["workloads", "input_cost_per_1m", "output_cost_per_1m"],
        },
    },
    {
        "name": "solve_breakeven_split",
        "description": (
            "Sweep batch workload share to find the lowest-cost split satisfying "
            "a target average turnaround SLA and optional monthly budget cap."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "monthly_requests": {"type": "number", "minimum": 0},
                "avg_input_tokens": {"type": "number", "minimum": 0},
                "avg_output_tokens": {"type": "number", "minimum": 0},
                "input_cost_per_1m": {"type": "number", "minimum": 0},
                "output_cost_per_1m": {"type": "number", "minimum": 0},
                "max_avg_turnaround_hours": {"type": "number", "minimum": 0.01, "default": 8.0},
                "monthly_budget_usd": {"type": "number", "minimum": 0},
                "batch_discount_rate": {"type": "number", "minimum": 0, "maximum": 0.9, "default": 0.5},
                "batch_turnaround_hours": {"type": "number", "minimum": 0.1, "default": 24.0},
                "cache_hit_ratio": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.0},
                "cache_read_multiplier": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.1},
                "step_pct": {"type": "integer", "minimum": 1, "maximum": 25, "default": 5},
            },
            "required": [
                "monthly_requests",
                "avg_input_tokens",
                "avg_output_tokens",
                "input_cost_per_1m",
                "output_cost_per_1m",
            ],
        },
    },
    {
        "name": "simulate_hourly_offpeak",
        "description": (
            "Simulate shifting deferrable requests from a 24-hour traffic profile "
            "into discounted off-peak billing hours."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "hourly_requests": {
                    "type": "array",
                    "description": "24 hourly request counts (0..23 UTC).",
                    "items": {"type": "number"},
                },
                "avg_input_tokens": {"type": "number", "minimum": 0},
                "avg_output_tokens": {"type": "number", "minimum": 0},
                "input_cost_per_1m": {"type": "number", "minimum": 0},
                "output_cost_per_1m": {"type": "number", "minimum": 0},
                "off_peak_hours": {"type": "array", "items": {"type": "integer"}},
                "off_peak_discount_rate": {"type": "number", "minimum": 0, "maximum": 0.9, "default": 0.35},
                "deferrable_peak_ratio": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.4},
                "days_per_month": {"type": "integer", "minimum": 28, "maximum": 31, "default": 30},
            },
            "required": [
                "hourly_requests",
                "avg_input_tokens",
                "avg_output_tokens",
                "input_cost_per_1m",
                "output_cost_per_1m",
            ],
        },
    },
]


def _num(val: Any, name: str, minimum: float | None = None, maximum: float | None = None) -> float:
    try:
        out = float(val)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Field '{name}' must be numeric.") from exc
    if math.isnan(out) or math.isinf(out):
        raise ValueError(f"Field '{name}' must be finite.")
    if minimum is not None and out < minimum:
        raise ValueError(f"Field '{name}' must be >= {minimum}.")
    if maximum is not None and out > maximum:
        raise ValueError(f"Field '{name}' must be <= {maximum}.")
    return out


def _mode_cost_usd(
    monthly_requests: float,
    avg_in_tok: float,
    avg_out_tok: float,
    in_price: float,
    out_price: float,
    price_multiplier: float,
    use_cache: bool,
    cache_hit_ratio: float,
    cache_read_multiplier: float,
) -> float:
    in_millions = (monthly_requests * avg_in_tok) / 1_000_000.0
    out_millions = (monthly_requests * avg_out_tok) / 1_000_000.0
    effective_in_factor = 1.0
    if use_cache:
        effective_in_factor = (1.0 - cache_hit_ratio) + cache_hit_ratio * cache_read_multiplier
    return price_multiplier * (in_millions * in_price * effective_in_factor + out_millions * out_price)


def compare_pricing_modes(
    monthly_requests: float,
    avg_input_tokens: float,
    avg_output_tokens: float,
    input_cost_per_1m: float,
    output_cost_per_1m: float,
    cache_hit_ratio: float = 0.0,
    cache_read_multiplier: float = 0.1,
    batch_discount_rate: float = 0.5,
    off_peak_discount_rate: float = 0.35,
) -> dict[str, Any]:
    """Compare monthly/annual cost across realtime, cached, off-peak, and batch modes."""
    m_req = _num(monthly_requests, "monthly_requests", minimum=0.0)
    avg_in = _num(avg_input_tokens, "avg_input_tokens", minimum=0.0)
    avg_out = _num(avg_output_tokens, "avg_output_tokens", minimum=0.0)
    in_p = _num(input_cost_per_1m, "input_cost_per_1m", minimum=0.0)
    out_p = _num(output_cost_per_1m, "output_cost_per_1m", minimum=0.0)
    cache_hit = _num(cache_hit_ratio, "cache_hit_ratio", minimum=0.0, maximum=1.0)
    cache_mult = _num(cache_read_multiplier, "cache_read_multiplier", minimum=0.0, maximum=1.0)
    batch_disc = _num(batch_discount_rate, "batch_discount_rate", minimum=0.0, maximum=0.9)
    offpeak_disc = _num(off_peak_discount_rate, "off_peak_discount_rate", minimum=0.0, maximum=0.9)

    multipliers = {
        "realtime": 1.0,
        "realtime_cached": 1.0,
        "off_peak": 1.0 - offpeak_disc,
        "batch": 1.0 - batch_disc,
        "batch_cached": 1.0 - batch_disc,
    }
    baseline_monthly = _mode_cost_usd(m_req, avg_in, avg_out, in_p, out_p, 1.0, False, cache_hit, cache_mult)
    modes: list[dict[str, Any]] = []

    for mode_name, meta in DEFAULT_MODE_PROFILES.items():
        monthly = _mode_cost_usd(
            m_req,
            avg_in,
            avg_out,
            in_p,
            out_p,
            multipliers[mode_name],
            bool(meta["uses_cache"]),
            cache_hit,
            cache_mult,
        )
        savings = baseline_monthly - monthly
        pct = (savings / baseline_monthly * 100.0) if baseline_monthly > 0 else 0.0
        total_tok_m = (m_req * (avg_in + avg_out)) / 1_000_000.0
        modes.append(
            {
                "mode": mode_name,
                "description": meta["description"],
                "turnaround_hours": meta["turnaround_hours"],
                "monthly_cost_usd": round(monthly, 4),
                "annual_cost_usd": round(monthly * 12.0, 2),
                "monthly_savings_usd": round(savings, 4),
                "savings_pct": round(pct, 2),
                "blended_cost_per_1m_tokens": round(monthly / total_tok_m, 4) if total_tok_m > 0 else 0.0,
            }
        )

    cheapest = min(modes, key=lambda item: item["monthly_cost_usd"])
    return {
        "plugin_id": PLUGIN_ID,
        "baseline_monthly_cost_usd": round(baseline_monthly, 4),
        "cheapest_mode": cheapest["mode"],
        "max_savings_pct": cheapest["savings_pct"],
        "modes": modes,
    }


def build_sla_tradeoff_matrix(
    workloads: list[dict[str, Any]],
    input_cost_per_1m: float,
    output_cost_per_1m: float,
    cache_hit_ratio: float = 0.3,
    cache_read_multiplier: float = 0.1,
    batch_discount_rate: float = 0.5,
    off_peak_discount_rate: float = 0.35,
) -> dict[str, Any]:
    """Match each workload to the cheapest execution mode honoring max turnaround SLA."""
    if not isinstance(workloads, list) or not workloads:
        raise ValueError("'workloads' must be a non-empty list.")

    rows: list[dict[str, Any]] = []
    total_baseline = 0.0
    total_optimized = 0.0

    for idx, wl in enumerate(workloads):
        if not isinstance(wl, dict):
            raise ValueError(f"workloads[{idx}] must be an object.")
        name = str(wl.get("name", f"workload_{idx}"))
        max_hours = _num(wl.get("max_turnaround_hours", 0.1), f"workloads[{idx}].max_turnaround_hours", minimum=0.0)
        local_cache = _num(wl.get("cache_hit_ratio", cache_hit_ratio), "cache_hit_ratio", minimum=0.0, maximum=1.0)
        comp = compare_pricing_modes(
            monthly_requests=_num(wl.get("monthly_requests", 0.0), "monthly_requests", minimum=0.0),
            avg_input_tokens=_num(wl.get("avg_input_tokens", 0.0), "avg_input_tokens", minimum=0.0),
            avg_output_tokens=_num(wl.get("avg_output_tokens", 0.0), "avg_output_tokens", minimum=0.0),
            input_cost_per_1m=input_cost_per_1m,
            output_cost_per_1m=output_cost_per_1m,
            cache_hit_ratio=local_cache,
            cache_read_multiplier=cache_read_multiplier,
            batch_discount_rate=batch_discount_rate,
            off_peak_discount_rate=off_peak_discount_rate,
        )
        eligible = [m for m in comp["modes"] if m["turnaround_hours"] <= max_hours]
        chosen = min(eligible, key=lambda m: m["monthly_cost_usd"]) if eligible else comp["modes"][0]
        total_baseline += comp["baseline_monthly_cost_usd"]
        total_optimized += chosen["monthly_cost_usd"]
        rows.append(
            {
                "workload": name,
                "max_turnaround_hours": max_hours,
                "sla_compliant": bool(eligible),
                "recommended_mode": chosen["mode"],
                "mode_turnaround_hours": chosen["turnaround_hours"],
                "baseline_monthly_usd": round(comp["baseline_monthly_cost_usd"], 2),
                "optimized_monthly_usd": round(chosen["monthly_cost_usd"], 2),
                "monthly_savings_usd": round(comp["baseline_monthly_cost_usd"] - chosen["monthly_cost_usd"], 2),
                "savings_pct": chosen["savings_pct"],
            }
        )

    total_savings = total_baseline - total_optimized
    pct = (total_savings / total_baseline * 100.0) if total_baseline > 0 else 0.0
    return {
        "plugin_id": PLUGIN_ID,
        "workload_count": len(rows),
        "total_baseline_monthly_usd": round(total_baseline, 2),
        "total_optimized_monthly_usd": round(total_optimized, 2),
        "total_monthly_savings_usd": round(total_savings, 2),
        "total_annual_savings_usd": round(total_savings * 12.0, 2),
        "blended_savings_pct": round(pct, 2),
        "matrix": rows,
    }


def solve_breakeven_split(
    monthly_requests: float,
    avg_input_tokens: float,
    avg_output_tokens: float,
    input_cost_per_1m: float,
    output_cost_per_1m: float,
    max_avg_turnaround_hours: float = 8.0,
    monthly_budget_usd: float | None = None,
    batch_discount_rate: float = 0.5,
    batch_turnaround_hours: float = 24.0,
    cache_hit_ratio: float = 0.0,
    cache_read_multiplier: float = 0.1,
    step_pct: int = 5,
) -> dict[str, Any]:
    """Find optimal realtime/batch split honoring turnaround SLA and optional budget."""
    m_req = _num(monthly_requests, "monthly_requests", minimum=0.0)
    avg_in = _num(avg_input_tokens, "avg_input_tokens", minimum=0.0)
    avg_out = _num(avg_output_tokens, "avg_output_tokens", minimum=0.0)
    in_p = _num(input_cost_per_1m, "input_cost_per_1m", minimum=0.0)
    out_p = _num(output_cost_per_1m, "output_cost_per_1m", minimum=0.0)
    max_avg_h = _num(max_avg_turnaround_hours, "max_avg_turnaround_hours", minimum=0.01)
    batch_disc = _num(batch_discount_rate, "batch_discount_rate", minimum=0.0, maximum=0.9)
    batch_h = _num(batch_turnaround_hours, "batch_turnaround_hours", minimum=0.1)
    cache_hit = _num(cache_hit_ratio, "cache_hit_ratio", minimum=0.0, maximum=1.0)
    cache_mult = _num(cache_read_multiplier, "cache_read_multiplier", minimum=0.0, maximum=1.0)
    if step_pct < 1 or step_pct > 25:
        raise ValueError("'step_pct' must be between 1 and 25.")

    rt_cost_full = _mode_cost_usd(m_req, avg_in, avg_out, in_p, out_p, 1.0, cache_hit > 0, cache_hit, cache_mult)
    batch_cost_full = _mode_cost_usd(m_req, avg_in, avg_out, in_p, out_p, 1.0 - batch_disc, cache_hit > 0, cache_hit, cache_mult)
    rt_turnaround = 0.01

    curve: list[dict[str, Any]] = []
    budget = _num(monthly_budget_usd, "monthly_budget_usd", minimum=0.0) if monthly_budget_usd is not None else None
    min_batch_for_budget: float | None = None
    best_sla_option: dict[str, Any] | None = None

    for pct in range(0, 101, int(step_pct)):
        batch_share = pct / 100.0
        rt_share = 1.0 - batch_share
        blended_cost = rt_share * rt_cost_full + batch_share * batch_cost_full
        avg_hours = rt_share * rt_turnaround + batch_share * batch_h
        meets_sla = avg_hours <= max_avg_h
        meets_budget = True if budget is None else (blended_cost <= budget)

        point = {
            "batch_share_pct": pct,
            "realtime_share_pct": 100 - pct,
            "monthly_cost_usd": round(blended_cost, 2),
            "avg_turnaround_hours": round(avg_hours, 2),
            "meets_sla": meets_sla,
            "meets_budget": meets_budget,
        }
        curve.append(point)
        if meets_sla and (best_sla_option is None or blended_cost < best_sla_option["monthly_cost_usd"]):
            best_sla_option = point
        if budget is not None and meets_budget and min_batch_for_budget is None:
            min_batch_for_budget = batch_share

    budget_feasible_with_sla = bool(
        best_sla_option is not None and (budget is None or best_sla_option["monthly_cost_usd"] <= budget)
    )
    return {
        "plugin_id": PLUGIN_ID,
        "realtime_only_monthly_usd": round(rt_cost_full, 2),
        "batch_only_monthly_usd": round(batch_cost_full, 2),
        "optimal_sla_split": best_sla_option,
        "min_batch_share_for_budget": min_batch_for_budget,
        "budget_feasible_with_sla": budget_feasible_with_sla,
        "curve": curve,
    }


def simulate_hourly_offpeak(
    hourly_requests: list[float],
    avg_input_tokens: float,
    avg_output_tokens: float,
    input_cost_per_1m: float,
    output_cost_per_1m: float,
    off_peak_hours: list[int] | None = None,
    off_peak_discount_rate: float = 0.35,
    deferrable_peak_ratio: float = 0.4,
    days_per_month: int = 30,
) -> dict[str, Any]:
    """Simulate cost savings from shifting deferrable peak traffic to off-peak hours."""
    if not isinstance(hourly_requests, list) or len(hourly_requests) != 24:
        raise ValueError("'hourly_requests' must contain exactly 24 hourly values.")
    off_hours = set(off_peak_hours if off_peak_hours is not None else [0, 1, 2, 3, 4, 5, 6, 22, 23])
    if any(not (0 <= int(h) <= 23) for h in off_hours):
        raise ValueError("'off_peak_hours' entries must be integers in 0..23.")
    offpeak_disc = _num(off_peak_discount_rate, "off_peak_discount_rate", minimum=0.0, maximum=0.9)
    defer_ratio = _num(deferrable_peak_ratio, "deferrable_peak_ratio", minimum=0.0, maximum=1.0)
    avg_in = _num(avg_input_tokens, "avg_input_tokens", minimum=0.0)
    avg_out = _num(avg_output_tokens, "avg_output_tokens", minimum=0.0)
    in_p = _num(input_cost_per_1m, "input_cost_per_1m", minimum=0.0)
    out_p = _num(output_cost_per_1m, "output_cost_per_1m", minimum=0.0)

    peak_reqs = 0.0
    natural_offpeak_reqs = 0.0
    for hour, raw in enumerate(hourly_requests):
        count = _num(raw, f"hourly_requests[{hour}]", minimum=0.0)
        if hour in off_hours:
            natural_offpeak_reqs += count
        else:
            peak_reqs += count

    shifted_reqs = peak_reqs * defer_ratio
    total_daily = peak_reqs + natural_offpeak_reqs
    remaining_peak_monthly = (peak_reqs - shifted_reqs) * days_per_month
    total_offpeak_monthly = (natural_offpeak_reqs + shifted_reqs) * days_per_month

    baseline_monthly = _mode_cost_usd(total_daily * days_per_month, avg_in, avg_out, in_p, out_p, 1.0, False, 0.0, 1.0)
    peak_cost = _mode_cost_usd(remaining_peak_monthly, avg_in, avg_out, in_p, out_p, 1.0, False, 0.0, 1.0)
    offpeak_cost = _mode_cost_usd(total_offpeak_monthly, avg_in, avg_out, in_p, out_p, 1.0 - offpeak_disc, False, 0.0, 1.0)
    optimized_monthly = peak_cost + offpeak_cost
    savings = baseline_monthly - optimized_monthly
    pct = (savings / baseline_monthly * 100.0) if baseline_monthly > 0 else 0.0

    return {
        "plugin_id": PLUGIN_ID,
        "daily_total_requests": round(total_daily, 2),
        "daily_natural_offpeak_requests": round(natural_offpeak_reqs, 2),
        "daily_shifted_to_offpeak_requests": round(shifted_reqs, 2),
        "daily_remaining_peak_requests": round(peak_reqs - shifted_reqs, 2),
        "off_peak_share_pct": round(((natural_offpeak_reqs + shifted_reqs) / total_daily * 100.0), 2) if total_daily > 0 else 0.0,
        "baseline_monthly_cost_usd": round(baseline_monthly, 2),
        "optimized_monthly_cost_usd": round(optimized_monthly, 2),
        "monthly_savings_usd": round(savings, 2),
        "annual_savings_usd": round(savings * 12.0, 2),
        "savings_pct": round(pct, 2),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "compare_pricing_modes":
        return compare_pricing_modes(
            monthly_requests=args.get("monthly_requests", 0),
            avg_input_tokens=args.get("avg_input_tokens", 0),
            avg_output_tokens=args.get("avg_output_tokens", 0),
            input_cost_per_1m=args.get("input_cost_per_1m", 0),
            output_cost_per_1m=args.get("output_cost_per_1m", 0),
            cache_hit_ratio=float(args.get("cache_hit_ratio", 0.0)),
            cache_read_multiplier=float(args.get("cache_read_multiplier", 0.1)),
            batch_discount_rate=float(args.get("batch_discount_rate", 0.5)),
            off_peak_discount_rate=float(args.get("off_peak_discount_rate", 0.35)),
        )
    if name == "build_sla_tradeoff_matrix":
        return build_sla_tradeoff_matrix(
            workloads=args.get("workloads", []),
            input_cost_per_1m=args.get("input_cost_per_1m", 0),
            output_cost_per_1m=args.get("output_cost_per_1m", 0),
            cache_hit_ratio=float(args.get("cache_hit_ratio", 0.3)),
            cache_read_multiplier=float(args.get("cache_read_multiplier", 0.1)),
            batch_discount_rate=float(args.get("batch_discount_rate", 0.5)),
            off_peak_discount_rate=float(args.get("off_peak_discount_rate", 0.35)),
        )
    if name == "solve_breakeven_split":
        return solve_breakeven_split(
            monthly_requests=args.get("monthly_requests", 0),
            avg_input_tokens=args.get("avg_input_tokens", 0),
            avg_output_tokens=args.get("avg_output_tokens", 0),
            input_cost_per_1m=args.get("input_cost_per_1m", 0),
            output_cost_per_1m=args.get("output_cost_per_1m", 0),
            max_avg_turnaround_hours=float(args.get("max_avg_turnaround_hours", 8.0)),
            monthly_budget_usd=args.get("monthly_budget_usd"),
            batch_discount_rate=float(args.get("batch_discount_rate", 0.5)),
            batch_turnaround_hours=float(args.get("batch_turnaround_hours", 24.0)),
            cache_hit_ratio=float(args.get("cache_hit_ratio", 0.0)),
            cache_read_multiplier=float(args.get("cache_read_multiplier", 0.1)),
            step_pct=int(args.get("step_pct", 5)),
        )
    if name == "simulate_hourly_offpeak":
        return simulate_hourly_offpeak(
            hourly_requests=args.get("hourly_requests", []),
            avg_input_tokens=args.get("avg_input_tokens", 0),
            avg_output_tokens=args.get("avg_output_tokens", 0),
            input_cost_per_1m=args.get("input_cost_per_1m", 0),
            output_cost_per_1m=args.get("output_cost_per_1m", 0),
            off_peak_hours=args.get("off_peak_hours"),
            off_peak_discount_rate=float(args.get("off_peak_discount_rate", 0.35)),
            deferrable_peak_ratio=float(args.get("deferrable_peak_ratio", 0.4)),
            days_per_month=int(args.get("days_per_month", 30)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="Sync vs Batch LLM Pricing Simulator CLI")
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
