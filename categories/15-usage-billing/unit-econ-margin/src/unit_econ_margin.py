"""AI SaaS Unit Economics & Margin Modeler (superai-unit-econ-margin).

Pure Python 3.12 stdlib MCP plugin calculating per-task/per-user AI COGS,
plan-tier gross margins, sensitivity matrices, and break-even pricing.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-unit-econ-margin"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "calculate_task_cogs",
        "description": (
            "Compute per-task and per-user monthly COGS across prompt, completion, "
            "embedding, tool calls, and infra overhead."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt_tokens_per_task": {"type": "number", "minimum": 0},
                "completion_tokens_per_task": {"type": "number", "minimum": 0},
                "input_cost_per_1m": {"type": "number", "minimum": 0},
                "output_cost_per_1m": {"type": "number", "minimum": 0},
                "embedding_tokens_per_task": {"type": "number", "minimum": 0, "default": 0},
                "embedding_cost_per_1m": {"type": "number", "minimum": 0, "default": 0.1},
                "tool_calls_per_task": {"type": "number", "minimum": 0, "default": 0},
                "cost_per_tool_call_usd": {"type": "number", "minimum": 0, "default": 0.001},
                "cache_hit_ratio": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.0},
                "cache_discount_rate": {"type": "number", "minimum": 0, "maximum": 0.95, "default": 0.5},
                "retry_multiplier": {"type": "number", "minimum": 1.0, "default": 1.0},
                "infra_overhead_per_task_usd": {"type": "number", "minimum": 0, "default": 0.0},
                "tasks_per_user_month": {"type": "number", "minimum": 0, "default": 100},
            },
            "required": [
                "prompt_tokens_per_task",
                "completion_tokens_per_task",
                "input_cost_per_1m",
                "output_cost_per_1m",
            ],
        },
    },
    {
        "name": "evaluate_plan_margins",
        "description": (
            "Evaluate gross profit, gross margin percentage, and power-user "
            "underwater risk across multiple SaaS pricing plans."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "plans": {"type": "array", "items": {"type": "object"}},
                "cogs_per_task_usd": {"type": "number", "minimum": 0},
                "payment_fee_pct": {"type": "number", "minimum": 0, "maximum": 20, "default": 2.9},
                "fixed_fee_per_user_usd": {"type": "number", "minimum": 0, "default": 0.3},
                "target_margin_pct": {"type": "number", "minimum": 0, "maximum": 99, "default": 70.0},
            },
            "required": ["plans", "cogs_per_task_usd"],
        },
    },
    {
        "name": "run_margin_sensitivity",
        "description": (
            "Generate a 2D gross margin sensitivity grid across usage multipliers "
            "and token price shift factors."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "plan_price_usd": {"type": "number", "exclusiveMinimum": 0},
                "base_monthly_ai_cogs_usd": {"type": "number", "minimum": 0},
                "fixed_non_ai_cogs_usd": {"type": "number", "minimum": 0, "default": 0.0},
                "usage_multipliers": {"type": "array", "items": {"type": "number"}},
                "price_multipliers": {"type": "array", "items": {"type": "number"}},
                "target_margin_pct": {"type": "number", "minimum": 0, "maximum": 99, "default": 70.0},
            },
            "required": ["plan_price_usd", "base_monthly_ai_cogs_usd"],
        },
    },
    {
        "name": "solve_breakeven_pricing",
        "description": (
            "Solve minimum monthly price for a target gross margin, break-even "
            "usage cap at a fixed price, and CAC payback months."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "monthly_user_cogs_usd": {"type": "number", "minimum": 0},
                "target_margin_pct": {"type": "number", "minimum": 0, "maximum": 95, "default": 70.0},
                "payment_fee_pct": {"type": "number", "minimum": 0, "maximum": 20, "default": 2.9},
                "fixed_fee_per_user_usd": {"type": "number", "minimum": 0, "default": 0.3},
                "cac_usd": {"type": "number", "minimum": 0, "default": 0.0},
                "monthly_churn_rate": {"type": "number", "minimum": 0.001, "maximum": 1.0, "default": 0.05},
                "proposed_price_usd": {"type": "number", "minimum": 0},
                "cogs_per_task_usd": {"type": "number", "minimum": 0},
            },
            "required": ["monthly_user_cogs_usd"],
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


def calculate_task_cogs(
    prompt_tokens_per_task: float,
    completion_tokens_per_task: float,
    input_cost_per_1m: float,
    output_cost_per_1m: float,
    embedding_tokens_per_task: float = 0.0,
    embedding_cost_per_1m: float = 0.1,
    tool_calls_per_task: float = 0.0,
    cost_per_tool_call_usd: float = 0.001,
    cache_hit_ratio: float = 0.0,
    cache_discount_rate: float = 0.5,
    retry_multiplier: float = 1.0,
    infra_overhead_per_task_usd: float = 0.0,
    tasks_per_user_month: float = 100.0,
) -> dict[str, Any]:
    """Calculate detailed per-task and monthly per-user AI COGS."""
    p_tok = _num(prompt_tokens_per_task, "prompt_tokens_per_task", minimum=0.0)
    c_tok = _num(completion_tokens_per_task, "completion_tokens_per_task", minimum=0.0)
    in_p = _num(input_cost_per_1m, "input_cost_per_1m", minimum=0.0)
    out_p = _num(output_cost_per_1m, "output_cost_per_1m", minimum=0.0)
    e_tok = _num(embedding_tokens_per_task, "embedding_tokens_per_task", minimum=0.0)
    e_p = _num(embedding_cost_per_1m, "embedding_cost_per_1m", minimum=0.0)
    t_calls = _num(tool_calls_per_task, "tool_calls_per_task", minimum=0.0)
    t_cost = _num(cost_per_tool_call_usd, "cost_per_tool_call_usd", minimum=0.0)
    cache_hit = _num(cache_hit_ratio, "cache_hit_ratio", minimum=0.0, maximum=1.0)
    cache_disc = _num(cache_discount_rate, "cache_discount_rate", minimum=0.0, maximum=0.95)
    retry_m = _num(retry_multiplier, "retry_multiplier", minimum=1.0)
    infra = _num(infra_overhead_per_task_usd, "infra_overhead_per_task_usd", minimum=0.0)
    tasks_m = _num(tasks_per_user_month, "tasks_per_user_month", minimum=0.0)

    prompt_cost = (p_tok / 1_000_000.0) * in_p * (1.0 - cache_hit * cache_disc) * retry_m
    completion_cost = (c_tok / 1_000_000.0) * out_p * retry_m
    embedding_cost = (e_tok / 1_000_000.0) * e_p
    tool_cost = t_calls * t_cost * retry_m
    total_per_task = prompt_cost + completion_cost + embedding_cost + tool_cost + infra

    shares: dict[str, float] = {}
    if total_per_task > 0:
        shares = {
            "prompt": round(prompt_cost / total_per_task * 100.0, 2),
            "completion": round(completion_cost / total_per_task * 100.0, 2),
            "embedding": round(embedding_cost / total_per_task * 100.0, 2),
            "tool_calls": round(tool_cost / total_per_task * 100.0, 2),
            "infra": round(infra / total_per_task * 100.0, 2),
        }

    return {
        "plugin_id": PLUGIN_ID,
        "cogs_per_task_usd": round(total_per_task, 6),
        "components_per_task_usd": {
            "prompt": round(prompt_cost, 6),
            "completion": round(completion_cost, 6),
            "embedding": round(embedding_cost, 6),
            "tool_calls": round(tool_cost, 6),
            "infra": round(infra, 6),
        },
        "component_share_pct": shares,
        "tasks_per_user_month": round(tasks_m, 2),
        "monthly_user_cogs_usd": round(total_per_task * tasks_m, 4),
        "cost_per_1k_tasks_usd": round(total_per_task * 1000.0, 4),
    }


def evaluate_plan_margins(
    plans: list[dict[str, Any]],
    cogs_per_task_usd: float,
    payment_fee_pct: float = 2.9,
    fixed_fee_per_user_usd: float = 0.3,
    target_margin_pct: float = 70.0,
) -> dict[str, Any]:
    """Evaluate unit margins across SaaS subscription plan tiers."""
    if not isinstance(plans, list) or not plans:
        raise ValueError("'plans' must be a non-empty list.")
    task_cogs = _num(cogs_per_task_usd, "cogs_per_task_usd", minimum=0.0)
    pay_pct = _num(payment_fee_pct, "payment_fee_pct", minimum=0.0, maximum=20.0)
    fixed_fee = _num(fixed_fee_per_user_usd, "fixed_fee_per_user_usd", minimum=0.0)
    target = _num(target_margin_pct, "target_margin_pct", minimum=0.0, maximum=99.0)

    results: list[dict[str, Any]] = []
    total_rev = 0.0
    total_gross_profit = 0.0

    for idx, plan in enumerate(plans):
        if not isinstance(plan, dict) or "name" not in plan:
            raise ValueError(f"plans[{idx}] must include 'name'.")
        name = str(plan["name"])
        price = _num(plan.get("monthly_price_usd", 0.0), f"{name}.monthly_price_usd", minimum=0.0)
        avg_tasks = _num(plan.get("avg_tasks_per_month", 0.0), f"{name}.avg_tasks_per_month", minimum=0.0)
        p95_tasks = _num(plan.get("p95_tasks_per_month", avg_tasks * 2.0), f"{name}.p95_tasks_per_month", minimum=0.0)
        users = int(_num(plan.get("users", 1), f"{name}.users", minimum=0))

        pay_cost = (price * (pay_pct / 100.0) + fixed_fee) if price > 0 else 0.0
        avg_total_cogs = avg_tasks * task_cogs + pay_cost
        p95_total_cogs = p95_tasks * task_cogs + pay_cost
        avg_gross_profit = price - avg_total_cogs
        p95_gross_profit = price - p95_total_cogs
        margin_pct = (avg_gross_profit / price * 100.0) if price > 0 else (-100.0 if avg_total_cogs > 0 else 0.0)
        p95_margin_pct = (p95_gross_profit / price * 100.0) if price > 0 else (-100.0 if p95_total_cogs > 0 else 0.0)

        if price == 0.0:
            health = "free_acquisition_cost"
        elif avg_gross_profit < 0:
            health = "negative_margin"
        elif margin_pct < target:
            health = "below_target"
        elif p95_gross_profit < 0:
            health = "power_user_risk"
        else:
            health = "healthy"

        total_rev += price * users
        total_gross_profit += avg_gross_profit * users
        results.append(
            {
                "plan": name,
                "users": users,
                "monthly_price_usd": round(price, 2),
                "avg_cogs_usd": round(avg_total_cogs, 4),
                "avg_gross_profit_usd": round(avg_gross_profit, 4),
                "avg_gross_margin_pct": round(margin_pct, 2),
                "p95_cogs_usd": round(p95_total_cogs, 4),
                "p95_gross_margin_pct": round(p95_margin_pct, 2),
                "power_user_underwater": p95_gross_profit < 0,
                "health": health,
            }
        )

    blended_margin = (total_gross_profit / total_rev * 100.0) if total_rev > 0 else 0.0
    return {
        "plugin_id": PLUGIN_ID,
        "target_margin_pct": target,
        "total_mrr_usd": round(total_rev, 2),
        "total_monthly_gross_profit_usd": round(total_gross_profit, 2),
        "blended_gross_margin_pct": round(blended_margin, 2),
        "plans": results,
    }


def run_margin_sensitivity(
    plan_price_usd: float,
    base_monthly_ai_cogs_usd: float,
    fixed_non_ai_cogs_usd: float = 0.0,
    usage_multipliers: list[float] | None = None,
    price_multipliers: list[float] | None = None,
    target_margin_pct: float = 70.0,
) -> dict[str, Any]:
    """Compute a 2D gross margin sensitivity matrix across usage and token prices."""
    plan_p = _num(plan_price_usd, "plan_price_usd", minimum=0.01)
    ai_cogs = _num(base_monthly_ai_cogs_usd, "base_monthly_ai_cogs_usd", minimum=0.0)
    fixed = _num(fixed_non_ai_cogs_usd, "fixed_non_ai_cogs_usd", minimum=0.0)
    target = _num(target_margin_pct, "target_margin_pct", minimum=0.0, maximum=99.0)
    u_mults = usage_multipliers if usage_multipliers else [0.5, 1.0, 1.5, 2.0, 3.0]
    p_mults = price_multipliers if price_multipliers else [0.5, 0.75, 1.0, 1.25, 1.5]

    grid: list[dict[str, Any]] = []
    safe_cells = 0
    for u in u_mults:
        u_val = _num(u, "usage_multiplier", minimum=0.0)
        row_cells: list[dict[str, Any]] = []
        for pm in p_mults:
            p_val = _num(pm, "price_multiplier", minimum=0.0)
            total_cogs = fixed + ai_cogs * u_val * p_val
            margin_pct = ((plan_p - total_cogs) / plan_p) * 100.0
            meets = margin_pct >= target
            if meets:
                safe_cells += 1
            row_cells.append(
                {
                    "price_multiplier": p_val,
                    "total_cogs_usd": round(total_cogs, 2),
                    "gross_margin_pct": round(margin_pct, 2),
                    "meets_target": meets,
                }
            )
        grid.append({"usage_multiplier": u_val, "cells": row_cells})

    total_cells = len(u_mults) * len(p_mults)
    return {
        "plugin_id": PLUGIN_ID,
        "plan_price_usd": round(plan_p, 2),
        "target_margin_pct": target,
        "safe_scenarios": safe_cells,
        "total_scenarios": total_cells,
        "robustness_pct": round(safe_cells / total_cells * 100.0, 1) if total_cells > 0 else 0.0,
        "grid": grid,
    }


def solve_breakeven_pricing(
    monthly_user_cogs_usd: float,
    target_margin_pct: float = 70.0,
    payment_fee_pct: float = 2.9,
    fixed_fee_per_user_usd: float = 0.3,
    cac_usd: float = 0.0,
    monthly_churn_rate: float = 0.05,
    proposed_price_usd: float | None = None,
    cogs_per_task_usd: float | None = None,
) -> dict[str, Any]:
    """Solve target subscription price, safe task cap, and LTV/CAC payback."""
    user_cogs = _num(monthly_user_cogs_usd, "monthly_user_cogs_usd", minimum=0.0)
    target = _num(target_margin_pct, "target_margin_pct", minimum=0.0, maximum=95.0)
    pay_pct = _num(payment_fee_pct, "payment_fee_pct", minimum=0.0, maximum=20.0)
    fixed_fee = _num(fixed_fee_per_user_usd, "fixed_fee_per_user_usd", minimum=0.0)
    cac = _num(cac_usd, "cac_usd", minimum=0.0)
    churn = _num(monthly_churn_rate, "monthly_churn_rate", minimum=0.001, maximum=1.0)

    denom = 1.0 - (target / 100.0) - (pay_pct / 100.0)
    if denom <= 0.0:
        raise ValueError("Combined target_margin_pct and payment_fee_pct must be < 100%.")
    min_price_target = (user_cogs + fixed_fee) / denom
    breakeven_price = (user_cogs + fixed_fee) / (1.0 - pay_pct / 100.0)

    effective_price = _num(proposed_price_usd, "proposed_price_usd", minimum=0.0) if proposed_price_usd is not None else min_price_target
    monthly_gross_profit = effective_price * (1.0 - pay_pct / 100.0) - fixed_fee - user_cogs
    payback_months = (cac / monthly_gross_profit) if (cac > 0 and monthly_gross_profit > 0) else None
    ltv_usd = (monthly_gross_profit / churn) if monthly_gross_profit > 0 else 0.0
    ltv_cac_ratio = (ltv_usd / cac) if cac > 0 else None

    safe_task_cap: int | None = None
    if cogs_per_task_usd is not None and float(cogs_per_task_usd) > 0:
        max_ai_budget = effective_price * (1.0 - target / 100.0 - pay_pct / 100.0) - fixed_fee
        safe_task_cap = max(0, int(math.floor(max_ai_budget / float(cogs_per_task_usd))))

    return {
        "plugin_id": PLUGIN_ID,
        "monthly_user_cogs_usd": round(user_cogs, 4),
        "breakeven_price_usd": round(breakeven_price, 2),
        "recommended_price_for_target_margin_usd": round(min_price_target, 2),
        "evaluated_price_usd": round(effective_price, 2),
        "monthly_gross_profit_usd": round(monthly_gross_profit, 2),
        "cac_payback_months": round(payback_months, 2) if payback_months is not None else None,
        "estimated_ltv_usd": round(ltv_usd, 2),
        "ltv_to_cac_ratio": round(ltv_cac_ratio, 2) if ltv_cac_ratio is not None else None,
        "safe_monthly_task_cap": safe_task_cap,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "calculate_task_cogs":
        return calculate_task_cogs(
            prompt_tokens_per_task=args.get("prompt_tokens_per_task", 0),
            completion_tokens_per_task=args.get("completion_tokens_per_task", 0),
            input_cost_per_1m=args.get("input_cost_per_1m", 0),
            output_cost_per_1m=args.get("output_cost_per_1m", 0),
            embedding_tokens_per_task=float(args.get("embedding_tokens_per_task", 0.0)),
            embedding_cost_per_1m=float(args.get("embedding_cost_per_1m", 0.1)),
            tool_calls_per_task=float(args.get("tool_calls_per_task", 0.0)),
            cost_per_tool_call_usd=float(args.get("cost_per_tool_call_usd", 0.001)),
            cache_hit_ratio=float(args.get("cache_hit_ratio", 0.0)),
            cache_discount_rate=float(args.get("cache_discount_rate", 0.5)),
            retry_multiplier=float(args.get("retry_multiplier", 1.0)),
            infra_overhead_per_task_usd=float(args.get("infra_overhead_per_task_usd", 0.0)),
            tasks_per_user_month=float(args.get("tasks_per_user_month", 100.0)),
        )
    if name == "evaluate_plan_margins":
        return evaluate_plan_margins(
            plans=args.get("plans", []),
            cogs_per_task_usd=args.get("cogs_per_task_usd", 0),
            payment_fee_pct=float(args.get("payment_fee_pct", 2.9)),
            fixed_fee_per_user_usd=float(args.get("fixed_fee_per_user_usd", 0.3)),
            target_margin_pct=float(args.get("target_margin_pct", 70.0)),
        )
    if name == "run_margin_sensitivity":
        return run_margin_sensitivity(
            plan_price_usd=args.get("plan_price_usd", 0),
            base_monthly_ai_cogs_usd=args.get("base_monthly_ai_cogs_usd", 0),
            fixed_non_ai_cogs_usd=float(args.get("fixed_non_ai_cogs_usd", 0.0)),
            usage_multipliers=args.get("usage_multipliers"),
            price_multipliers=args.get("price_multipliers"),
            target_margin_pct=float(args.get("target_margin_pct", 70.0)),
        )
    if name == "solve_breakeven_pricing":
        return solve_breakeven_pricing(
            monthly_user_cogs_usd=args.get("monthly_user_cogs_usd", 0),
            target_margin_pct=float(args.get("target_margin_pct", 70.0)),
            payment_fee_pct=float(args.get("payment_fee_pct", 2.9)),
            fixed_fee_per_user_usd=float(args.get("fixed_fee_per_user_usd", 0.3)),
            cac_usd=float(args.get("cac_usd", 0.0)),
            monthly_churn_rate=float(args.get("monthly_churn_rate", 0.05)),
            proposed_price_usd=args.get("proposed_price_usd"),
            cogs_per_task_usd=args.get("cogs_per_task_usd"),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="AI SaaS Unit Economics & Margin Modeler CLI")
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
