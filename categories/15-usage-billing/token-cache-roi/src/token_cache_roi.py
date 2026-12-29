"""System Prompt Caching Break-Even Modeler (pure Python 3.12 stdlib)."""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-token-cache-roi"

TTL_MODES = ("fixed", "sliding")


def _require_non_negative(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a number")
    num = float(value)
    if not math.isfinite(num) or num < 0.0:
        raise ValueError(f"{field} must be a finite non-negative number")
    return num


def _require_positive(value: Any, field: str) -> float:
    num = _require_non_negative(value, field)
    if num <= 0.0:
        raise ValueError(f"{field} must be > 0")
    return num


def calculate_cache_breakeven(
    prefix_tokens: float,
    input_price_per_1m: float,
    write_multiplier: float = 1.25,
    read_multiplier: float = 0.10,
    min_cacheable_tokens: int = 1024,
    expected_reuses_per_write: float = 5.0,
) -> dict[str, Any]:
    """Solve exact cache reuse-count break-even and savings per write cycle."""
    tokens = _require_positive(prefix_tokens, "prefix_tokens")
    price = _require_non_negative(input_price_per_1m, "input_price_per_1m")
    w_mult = _require_non_negative(write_multiplier, "write_multiplier")
    r_mult = _require_non_negative(read_multiplier, "read_multiplier")
    if isinstance(min_cacheable_tokens, bool) or not isinstance(min_cacheable_tokens, int) or min_cacheable_tokens < 0:
        raise ValueError("min_cacheable_tokens must be a non-negative integer")
    reuses = _require_non_negative(expected_reuses_per_write, "expected_reuses_per_write")

    eligible = tokens >= min_cacheable_tokens
    uncached_unit = (tokens / 1_000_000.0) * price
    write_unit = uncached_unit * w_mult
    read_unit = uncached_unit * r_mult

    # Total requests in cycle = 1 (write) + R (reads)
    # Break-even: write_mult + R * read_mult <= 1 + R  =>  R >= (write_mult - 1) / (1 - read_mult)
    if r_mult >= 1.0:
        breakeven_reuses: float | None = None
        breakeven_ceil: int | None = None
    elif w_mult <= 1.0:
        breakeven_reuses = 0.0
        breakeven_ceil = 0
    else:
        breakeven_reuses = (w_mult - 1.0) / (1.0 - r_mult)
        breakeven_ceil = math.ceil(breakeven_reuses)

    uncached_cycle = uncached_unit * (1.0 + reuses)
    cached_cycle = write_unit + read_unit * reuses if eligible else uncached_cycle
    cycle_savings = uncached_cycle - cached_cycle
    savings_pct = round((cycle_savings / uncached_cycle) * 100.0, 2) if uncached_cycle > 0.0 else 0.0
    max_asymptotic_pct = round((1.0 - r_mult) * 100.0, 2) if (eligible and r_mult < 1.0) else 0.0

    profitable = eligible and cycle_savings > 0.0
    if not eligible:
        recommendation = "prefix_below_min_tokens"
    elif profitable:
        recommendation = "enable_caching"
    else:
        recommendation = "skip_caching_unprofitable"

    return {
        "plugin_id": PLUGIN_ID,
        "eligible": eligible,
        "profitable": profitable,
        "recommendation": recommendation,
        "uncached_cost_per_call_usd": round(uncached_unit, 6),
        "cache_write_cost_usd": round(write_unit, 6),
        "cache_read_cost_usd": round(read_unit, 6),
        "breakeven_reuses": round(breakeven_reuses, 4) if breakeven_reuses is not None else None,
        "breakeven_reuses_ceil": breakeven_ceil,
        "max_asymptotic_savings_pct": max_asymptotic_pct,
        "cycle_evaluation": {
            "expected_reuses_per_write": reuses,
            "uncached_cycle_usd": round(uncached_cycle, 6),
            "cached_cycle_usd": round(cached_cycle, 6),
            "savings_usd": round(cycle_savings, 6),
            "savings_pct": savings_pct,
        },
    }


def simulate_ttl_economics(
    prefix_tokens: float,
    dynamic_input_tokens: float,
    requests_per_hour: float,
    input_price_per_1m: float = 3.0,
    ttl_minutes: float = 5.0,
    ttl_mode: str = "sliding",
    write_multiplier: float = 1.25,
    read_multiplier: float = 0.10,
    min_cacheable_tokens: int = 1024,
    active_hours_per_month: float = 720.0,
) -> dict[str, Any]:
    """Model monthly caching spend and hit rate for fixed vs sliding TTL windows."""
    if ttl_mode not in TTL_MODES:
        raise ValueError(f"ttl_mode must be one of {TTL_MODES}")
    p_tok = _require_positive(prefix_tokens, "prefix_tokens")
    d_tok = _require_non_negative(dynamic_input_tokens, "dynamic_input_tokens")
    rph = _require_non_negative(requests_per_hour, "requests_per_hour")
    price = _require_non_negative(input_price_per_1m, "input_price_per_1m")
    ttl_m = _require_positive(ttl_minutes, "ttl_minutes")
    w_mult = _require_non_negative(write_multiplier, "write_multiplier")
    r_mult = _require_non_negative(read_multiplier, "read_multiplier")
    hours_m = _require_positive(active_hours_per_month, "active_hours_per_month")

    total_requests = rph * hours_m
    eligible = p_tok >= min_cacheable_tokens
    lam_ttl = rph * (ttl_m / 60.0)

    if total_requests == 0.0:
        hit_rate = 0.0
        reuses_per_write = 0.0
    elif ttl_mode == "sliding":
        # Memoryless Poisson arrivals: next call hits iff inter-arrival <= TTL
        hit_rate = 1.0 - math.exp(-lam_ttl)
        reuses_per_write = hit_rate / max(1e-9, 1.0 - hit_rate) if hit_rate < 0.999999 else lam_ttl * 100.0
    else:
        # Fixed window: 1 cold write + Poisson(lam_ttl) hits inside window
        expected_hits = lam_ttl
        reuses_per_write = expected_hits
        hit_rate = expected_hits / (1.0 + expected_hits)

    baseline_prefix = total_requests * (p_tok / 1_000_000.0) * price
    dynamic_cost = total_requests * (d_tok / 1_000_000.0) * price
    if eligible:
        writes = total_requests * (1.0 - hit_rate)
        reads = total_requests * hit_rate
        cached_prefix = (writes * w_mult + reads * r_mult) * (p_tok / 1_000_000.0) * price
    else:
        writes = total_requests
        reads = 0.0
        cached_prefix = baseline_prefix

    baseline_total = baseline_prefix + dynamic_cost
    cached_total = cached_prefix + dynamic_cost
    savings = baseline_total - cached_total
    savings_pct = round((savings / baseline_total) * 100.0, 2) if baseline_total > 0.0 else 0.0

    return {
        "plugin_id": PLUGIN_ID,
        "ttl_mode": ttl_mode,
        "ttl_minutes": ttl_m,
        "eligible": eligible,
        "monthly_requests": round(total_requests),
        "expected_requests_per_ttl": round(lam_ttl, 3),
        "cache_hit_rate_pct": round(hit_rate * 100.0, 2),
        "avg_reuses_per_write": round(reuses_per_write, 2),
        "estimated_writes": round(writes),
        "estimated_reads": round(reads),
        "baseline_monthly_usd": round(baseline_total, 2),
        "cached_monthly_usd": round(cached_total, 2),
        "net_monthly_savings_usd": round(savings, 2),
        "net_savings_pct": savings_pct,
        "should_enable": bool(eligible and savings > 0.0),
    }


def cache_sensitivity_grid(
    prefix_tokens: float,
    input_price_per_1m: float = 3.0,
    write_multiplier: float = 1.25,
    reuse_counts: list[float] | None = None,
    read_multipliers: list[float] | None = None,
) -> dict[str, Any]:
    """Sweep reuse counts vs read multipliers to map caching profitability."""
    if reuse_counts is None:
        reuses = [0.0, 1.0, 2.0, 5.0, 10.0, 25.0]
    else:
        if not isinstance(reuse_counts, list) or not reuse_counts:
            raise ValueError("reuse_counts must be a non-empty list")
        reuses = [_require_non_negative(v, "reuse_counts[]") for v in reuse_counts]

    if read_multipliers is None:
        rmults = [0.05, 0.10, 0.25, 0.50]
    else:
        if not isinstance(read_multipliers, list) or not read_multipliers:
            raise ValueError("read_multipliers must be a non-empty list")
        rmults = [_require_non_negative(v, "read_multipliers[]") for v in read_multipliers]

    cells: list[dict[str, Any]] = []
    profitable_count = 0
    for rm in rmults:
        for r_cnt in reuses:
            res = calculate_cache_breakeven(
                prefix_tokens=prefix_tokens,
                input_price_per_1m=input_price_per_1m,
                write_multiplier=write_multiplier,
                read_multiplier=rm,
                expected_reuses_per_write=r_cnt,
            )
            if res["profitable"]:
                profitable_count += 1
            cells.append(
                {
                    "read_multiplier": rm,
                    "expected_reuses_per_write": r_cnt,
                    "savings_pct": res["cycle_evaluation"]["savings_pct"],
                    "profitable": res["profitable"],
                }
            )
    return {
        "plugin_id": PLUGIN_ID,
        "cell_count": len(cells),
        "profitable_cells": profitable_count,
        "grid": cells,
    }


def rank_prompt_endpoints(
    endpoints: list[dict[str, Any]],
    default_price_per_1m: float = 3.0,
    ttl_minutes: float = 5.0,
    write_multiplier: float = 1.25,
    read_multiplier: float = 0.10,
    min_cacheable_tokens: int = 1024,
) -> dict[str, Any]:
    """Rank API endpoints by net monthly caching savings and readiness."""
    if not isinstance(endpoints, list) or not endpoints:
        raise ValueError("endpoints must be a non-empty list")
    ranked: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, ep in enumerate(endpoints):
        if not isinstance(ep, dict):
            raise ValueError(f"endpoints[{idx}] must be an object")
        name = str(ep.get("endpoint", "")).strip()
        if not name:
            raise ValueError(f"endpoints[{idx}].endpoint is required")
        if name in seen:
            raise ValueError(f"Duplicate endpoint: {name}")
        seen.add(name)
        sim = simulate_ttl_economics(
            prefix_tokens=ep.get("prefix_tokens", 0.0),
            dynamic_input_tokens=ep.get("dynamic_input_tokens", 0.0),
            requests_per_hour=ep.get("requests_per_hour", 0.0),
            input_price_per_1m=ep.get("input_price_per_1m", default_price_per_1m),
            ttl_minutes=ep.get("ttl_minutes", ttl_minutes),
            write_multiplier=write_multiplier,
            read_multiplier=read_multiplier,
            min_cacheable_tokens=min_cacheable_tokens,
        )
        if not sim["eligible"]:
            action = "pad_or_skip_below_min_tokens"
        elif sim["net_monthly_savings_usd"] > 0.0:
            action = "enable_caching"
        else:
            action = "use_longer_ttl_or_skip"
        ranked.append(
            {
                "endpoint": name,
                "eligible": sim["eligible"],
                "cache_hit_rate_pct": sim["cache_hit_rate_pct"],
                "baseline_monthly_usd": sim["baseline_monthly_usd"],
                "net_monthly_savings_usd": sim["net_monthly_savings_usd"],
                "net_savings_pct": sim["net_savings_pct"],
                "recommended_action": action,
            }
        )
    ranked.sort(key=lambda r: (-r["net_monthly_savings_usd"], r["endpoint"]))
    total_sav = sum(r["net_monthly_savings_usd"] for r in ranked if r["net_monthly_savings_usd"] > 0.0)
    return {
        "plugin_id": PLUGIN_ID,
        "endpoint_count": len(ranked),
        "total_monthly_savings_usd": round(total_sav, 2),
        "endpoints": ranked,
    }


TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "calculate_cache_breakeven",
        "description": "Solve exact cache reuse-count break-even threshold and cycle savings.",
        "inputSchema": {
            "type": "object",
            "required": ["prefix_tokens", "input_price_per_1m"],
            "properties": {
                "prefix_tokens": {"type": "number", "exclusiveMinimum": 0},
                "input_price_per_1m": {"type": "number", "minimum": 0},
                "write_multiplier": {"type": "number", "default": 1.25},
                "read_multiplier": {"type": "number", "default": 0.10},
                "min_cacheable_tokens": {"type": "integer", "default": 1024},
                "expected_reuses_per_write": {"type": "number", "default": 5.0},
            },
        },
    },
    {
        "name": "simulate_ttl_economics",
        "description": "Simulate monthly prompt caching hit rate and net savings for fixed or sliding TTL.",
        "inputSchema": {
            "type": "object",
            "required": ["prefix_tokens", "dynamic_input_tokens", "requests_per_hour"],
            "properties": {
                "prefix_tokens": {"type": "number", "exclusiveMinimum": 0},
                "dynamic_input_tokens": {"type": "number", "minimum": 0},
                "requests_per_hour": {"type": "number", "minimum": 0},
                "input_price_per_1m": {"type": "number", "default": 3.0},
                "ttl_minutes": {"type": "number", "default": 5.0},
                "ttl_mode": {"type": "string", "enum": list(TTL_MODES), "default": "sliding"},
                "write_multiplier": {"type": "number", "default": 1.25},
                "read_multiplier": {"type": "number", "default": 0.10},
            },
        },
    },
    {
        "name": "cache_sensitivity_grid",
        "description": "Sweep reuse counts vs read multipliers to map caching profitability.",
        "inputSchema": {
            "type": "object",
            "required": ["prefix_tokens"],
            "properties": {
                "prefix_tokens": {"type": "number", "exclusiveMinimum": 0},
                "input_price_per_1m": {"type": "number", "default": 3.0},
                "write_multiplier": {"type": "number", "default": 1.25},
                "reuse_counts": {"type": "array", "items": {"type": "number"}},
                "read_multipliers": {"type": "array", "items": {"type": "number"}},
            },
        },
    },
    {
        "name": "rank_prompt_endpoints",
        "description": "Rank API endpoints by net monthly caching savings and eligibility.",
        "inputSchema": {
            "type": "object",
            "required": ["endpoints"],
            "properties": {
                "endpoints": {"type": "array", "minItems": 1},
                "default_price_per_1m": {"type": "number", "default": 3.0},
                "ttl_minutes": {"type": "number", "default": 5.0},
            },
        },
    },
]


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call to the prompt cache ROI functions."""
    args = arguments if arguments is not None else {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    if name == "calculate_cache_breakeven":
        return calculate_cache_breakeven(**args)
    if name == "simulate_ttl_economics":
        return simulate_ttl_economics(**args)
    if name == "cache_sensitivity_grid":
        return cache_sensitivity_grid(**args)
    if name == "rank_prompt_endpoints":
        return rank_prompt_endpoints(**args)
    raise ValueError(f"Unknown tool: {name}")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(description="System Prompt Caching Break-Even Modeler")
    parser.add_argument("--list-tools", action="store_true", help="Print MCP tool specs as JSON")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, indent=2, ensure_ascii=False))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        arguments = json.loads(parsed.args)
        result = handle_tool_call(parsed.tool, arguments)
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
