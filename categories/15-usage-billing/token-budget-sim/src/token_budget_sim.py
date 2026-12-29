"""Multi-User Monthly Token Pool Simulator (superai-token-budget-sim).

Pure Python 3.12 stdlib MCP plugin running deterministic Monte Carlo simulations
of shared multi-user monthly token pools under bursty demand, rollover rules,
and soft-warning thresholds.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
import sys
from typing import Any

PLUGIN_ID = "superai-token-budget-sim"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_token_pool",
        "description": (
            "Run seeded Monte Carlo trials of monthly multi-user token consumption "
            "against a shared pool and soft-warning trigger."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "user_count": {"type": "integer", "minimum": 1},
                "avg_tokens_per_user": {"type": "number", "exclusiveMinimum": 0},
                "pool_tokens": {"type": "number", "exclusiveMinimum": 0},
                "burst_cv": {"type": "number", "minimum": 0, "maximum": 5.0, "default": 0.6},
                "soft_warning_pct": {"type": "number", "minimum": 1, "maximum": 100, "default": 80.0},
                "overage_cost_per_1m": {"type": "number", "minimum": 0, "default": 0.0},
                "trials": {"type": "integer", "minimum": 10, "maximum": 5000, "default": 500},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["user_count", "avg_tokens_per_user", "pool_tokens"],
        },
    },
    {
        "name": "evaluate_rollover_policy",
        "description": (
            "Simulate multi-month token pool rollover with carry-over ratio and "
            "maximum banked cap, measuring waste and exhaustion events."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "monthly_grant_tokens": {"type": "number", "exclusiveMinimum": 0},
                "monthly_demands": {"type": "array", "items": {"type": "number"}},
                "rollover_ratio": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.5},
                "max_rollover_multiplier": {"type": "number", "minimum": 0, "default": 1.0},
            },
            "required": ["monthly_grant_tokens", "monthly_demands"],
        },
    },
    {
        "name": "size_pool_for_confidence",
        "description": (
            "Compute the minimum shared token pool meeting a target non-exhaustion "
            "confidence level (e.g. 95% or 99%) via Monte Carlo quantiles."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "user_count": {"type": "integer", "minimum": 1},
                "avg_tokens_per_user": {"type": "number", "exclusiveMinimum": 0},
                "burst_cv": {"type": "number", "minimum": 0, "maximum": 5.0, "default": 0.6},
                "confidence_pct": {"type": "number", "minimum": 50, "maximum": 99.5, "default": 95.0},
                "trials": {"type": "integer", "minimum": 50, "maximum": 5000, "default": 600},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["user_count", "avg_tokens_per_user"],
        },
    },
    {
        "name": "compare_pooled_vs_per_user",
        "description": (
            "Quantify statistical multiplexing savings from pooling tokens across "
            "users versus fixed individual per-seat quotas."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "user_count": {"type": "integer", "minimum": 2},
                "avg_tokens_per_user": {"type": "number", "exclusiveMinimum": 0},
                "burst_cv": {"type": "number", "minimum": 0, "maximum": 5.0, "default": 0.6},
                "confidence_pct": {"type": "number", "minimum": 50, "maximum": 99.5, "default": 95.0},
                "trials": {"type": "integer", "minimum": 50, "maximum": 5000, "default": 500},
                "seed": {"type": "integer", "default": 42},
            },
            "required": ["user_count", "avg_tokens_per_user"],
        },
    },
]


def _num(val: Any, name: str, minimum: float | None = None, maximum: float | None = None, strict_pos: bool = False) -> float:
    try:
        out = float(val)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Field '{name}' must be numeric.") from exc
    if math.isnan(out) or math.isinf(out):
        raise ValueError(f"Field '{name}' must be finite.")
    if strict_pos and out <= 0.0:
        raise ValueError(f"Field '{name}' must be > 0.")
    if minimum is not None and out < minimum:
        raise ValueError(f"Field '{name}' must be >= {minimum}.")
    if maximum is not None and out > maximum:
        raise ValueError(f"Field '{name}' must be <= {maximum}.")
    return out


def _percentile(sorted_vals: list[float], q: float) -> float:
    if not sorted_vals:
        return 0.0
    pos = (len(sorted_vals) - 1) * q
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def _sample_lognormal(rng: random.Random, mean: float, cv: float) -> float:
    if cv <= 0.0:
        return mean
    sigma2 = math.log(1.0 + cv * cv)
    sigma = math.sqrt(sigma2)
    mu = math.log(mean) - 0.5 * sigma2
    return rng.lognormvariate(mu, sigma)


def simulate_token_pool(
    user_count: int,
    avg_tokens_per_user: float,
    pool_tokens: float,
    burst_cv: float = 0.6,
    soft_warning_pct: float = 80.0,
    overage_cost_per_1m: float = 0.0,
    trials: int = 500,
    seed: int = 42,
) -> dict[str, Any]:
    """Run seeded Monte Carlo simulation of a shared monthly token pool."""
    users = int(_num(user_count, "user_count", minimum=1))
    avg_u = _num(avg_tokens_per_user, "avg_tokens_per_user", strict_pos=True)
    pool = _num(pool_tokens, "pool_tokens", strict_pos=True)
    cv = _num(burst_cv, "burst_cv", minimum=0.0, maximum=5.0)
    warn_pct = _num(soft_warning_pct, "soft_warning_pct", minimum=1.0, maximum=100.0)
    over_rate = _num(overage_cost_per_1m, "overage_cost_per_1m", minimum=0.0)
    n_trials = int(_num(trials, "trials", minimum=10, maximum=5000))

    rng = random.Random(int(seed))
    totals: list[float] = []
    warn_threshold = pool * (warn_pct / 100.0)
    exhausted = 0
    warned = 0
    overage_sum = 0.0

    for _ in range(n_trials):
        demand = sum(_sample_lognormal(rng, avg_u, cv) for _ in range(users))
        totals.append(demand)
        if demand >= warn_threshold:
            warned += 1
        if demand > pool:
            exhausted += 1
            overage_sum += demand - pool

    totals.sort()
    avg_overage = overage_sum / n_trials
    return {
        "plugin_id": PLUGIN_ID,
        "trials": n_trials,
        "seed": int(seed),
        "pool_tokens": round(pool, 0),
        "mean_demand_tokens": round(statistics.fmean(totals), 0),
        "p50_demand_tokens": round(_percentile(totals, 0.50), 0),
        "p90_demand_tokens": round(_percentile(totals, 0.90), 0),
        "p95_demand_tokens": round(_percentile(totals, 0.95), 0),
        "p99_demand_tokens": round(_percentile(totals, 0.99), 0),
        "soft_warning_prob_pct": round((warned / n_trials) * 100.0, 2),
        "exhaustion_prob_pct": round((exhausted / n_trials) * 100.0, 2),
        "expected_overage_tokens": round(avg_overage, 0),
        "expected_overage_cost_usd": round((avg_overage / 1_000_000.0) * over_rate, 4),
    }


def evaluate_rollover_policy(
    monthly_grant_tokens: float,
    monthly_demands: list[float],
    rollover_ratio: float = 0.5,
    max_rollover_multiplier: float = 1.0,
) -> dict[str, Any]:
    """Simulate monthly rollover carry-over, expired waste, and stockouts."""
    grant = _num(monthly_grant_tokens, "monthly_grant_tokens", strict_pos=True)
    if not isinstance(monthly_demands, list) or not monthly_demands:
        raise ValueError("'monthly_demands' must be a non-empty list.")
    r_ratio = _num(rollover_ratio, "rollover_ratio", minimum=0.0, maximum=1.0)
    max_mult = _num(max_rollover_multiplier, "max_rollover_multiplier", minimum=0.0)
    max_banked = grant * max_mult

    banked = 0.0
    expired_total = 0.0
    shortfall_total = 0.0
    stockout_months = 0
    timeline: list[dict[str, Any]] = []

    for idx, raw in enumerate(monthly_demands):
        demand = _num(raw, f"monthly_demands[{idx}]", minimum=0.0)
        available = grant + banked
        used = min(available, demand)
        shortfall = max(0.0, demand - available)
        leftover = max(0.0, available - demand)
        next_banked = min(max_banked, leftover * r_ratio)
        expired = leftover - next_banked

        if shortfall > 0:
            stockout_months += 1
        expired_total += expired
        shortfall_total += shortfall
        banked = next_banked
        timeline.append(
            {
                "month": idx + 1,
                "available_tokens": round(available, 0),
                "demand_tokens": round(demand, 0),
                "shortfall_tokens": round(shortfall, 0),
                "expired_tokens": round(expired, 0),
                "rolled_over_tokens": round(banked, 0),
            }
        )

    return {
        "plugin_id": PLUGIN_ID,
        "months": len(monthly_demands),
        "stockout_months": stockout_months,
        "total_shortfall_tokens": round(shortfall_total, 0),
        "total_expired_tokens": round(expired_total, 0),
        "ending_rollover_tokens": round(banked, 0),
        "timeline": timeline,
    }


def size_pool_for_confidence(
    user_count: int,
    avg_tokens_per_user: float,
    burst_cv: float = 0.6,
    confidence_pct: float = 95.0,
    trials: int = 600,
    seed: int = 42,
) -> dict[str, Any]:
    """Size minimum shared token pool for target non-exhaustion confidence."""
    users = int(_num(user_count, "user_count", minimum=1))
    avg_u = _num(avg_tokens_per_user, "avg_tokens_per_user", strict_pos=True)
    cv = _num(burst_cv, "burst_cv", minimum=0.0, maximum=5.0)
    conf = _num(confidence_pct, "confidence_pct", minimum=50.0, maximum=99.5)
    n_trials = int(_num(trials, "trials", minimum=50, maximum=5000))

    rng = random.Random(int(seed))
    totals = sorted(sum(_sample_lognormal(rng, avg_u, cv) for _ in range(users)) for _ in range(n_trials))
    required_pool = _percentile(totals, conf / 100.0)
    expected_total = users * avg_u
    return {
        "plugin_id": PLUGIN_ID,
        "confidence_pct": conf,
        "expected_mean_tokens": round(expected_total, 0),
        "recommended_pool_tokens": round(math.ceil(required_pool), 0),
        "buffer_over_mean_pct": round(((required_pool - expected_total) / expected_total) * 100.0, 2),
    }


def compare_pooled_vs_per_user(
    user_count: int,
    avg_tokens_per_user: float,
    burst_cv: float = 0.6,
    confidence_pct: float = 95.0,
    trials: int = 500,
    seed: int = 42,
) -> dict[str, Any]:
    """Compare shared pooled quota sizing vs fixed per-user quotas."""
    users = int(_num(user_count, "user_count", minimum=2))
    pooled = size_pool_for_confidence(users, avg_tokens_per_user, burst_cv, confidence_pct, trials, seed)
    single_user = size_pool_for_confidence(1, avg_tokens_per_user, burst_cv, confidence_pct, trials, seed + 1)

    fixed_total = single_user["recommended_pool_tokens"] * users
    pooled_total = pooled["recommended_pool_tokens"]
    savings = max(0.0, fixed_total - pooled_total)
    pct = (savings / fixed_total * 100.0) if fixed_total > 0 else 0.0
    return {
        "plugin_id": PLUGIN_ID,
        "user_count": users,
        "confidence_pct": confidence_pct,
        "fixed_per_user_quota_tokens": single_user["recommended_pool_tokens"],
        "fixed_total_pool_tokens": round(fixed_total, 0),
        "shared_pool_tokens": pooled_total,
        "tokens_saved": round(savings, 0),
        "multiplexing_savings_pct": round(pct, 2),
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "simulate_token_pool":
        return simulate_token_pool(
            user_count=int(args.get("user_count", 1)),
            avg_tokens_per_user=args.get("avg_tokens_per_user", 0),
            pool_tokens=args.get("pool_tokens", 0),
            burst_cv=float(args.get("burst_cv", 0.6)),
            soft_warning_pct=float(args.get("soft_warning_pct", 80.0)),
            overage_cost_per_1m=float(args.get("overage_cost_per_1m", 0.0)),
            trials=int(args.get("trials", 500)),
            seed=int(args.get("seed", 42)),
        )
    if name == "evaluate_rollover_policy":
        return evaluate_rollover_policy(
            monthly_grant_tokens=args.get("monthly_grant_tokens", 0),
            monthly_demands=args.get("monthly_demands", []),
            rollover_ratio=float(args.get("rollover_ratio", 0.5)),
            max_rollover_multiplier=float(args.get("max_rollover_multiplier", 1.0)),
        )
    if name == "size_pool_for_confidence":
        return size_pool_for_confidence(
            user_count=int(args.get("user_count", 1)),
            avg_tokens_per_user=args.get("avg_tokens_per_user", 0),
            burst_cv=float(args.get("burst_cv", 0.6)),
            confidence_pct=float(args.get("confidence_pct", 95.0)),
            trials=int(args.get("trials", 600)),
            seed=int(args.get("seed", 42)),
        )
    if name == "compare_pooled_vs_per_user":
        return compare_pooled_vs_per_user(
            user_count=int(args.get("user_count", 2)),
            avg_tokens_per_user=args.get("avg_tokens_per_user", 0),
            burst_cv=float(args.get("burst_cv", 0.6)),
            confidence_pct=float(args.get("confidence_pct", 95.0)),
            trials=int(args.get("trials", 500)),
            seed=int(args.get("seed", 42)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="Multi-User Monthly Token Pool Simulator CLI")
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
