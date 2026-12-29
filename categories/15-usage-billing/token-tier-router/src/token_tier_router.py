"""Budget-Aware Model Tier Routing Planner (superai-token-tier-router).

Pure Python 3.12 stdlib MCP plugin that scores task complexity against quality
floors and remaining budgets to route requests across nano, mid, and flagship
model tiers with Pareto savings summaries.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-token-tier-router"

DEFAULT_TIERS: list[dict[str, Any]] = [
    {
        "tier": "nano",
        "model_alias": "tier-nano",
        "input_cost_per_1m": 0.15,
        "output_cost_per_1m": 0.60,
        "base_quality": 0.78,
        "max_context": 32_000,
    },
    {
        "tier": "mid",
        "model_alias": "tier-mid",
        "input_cost_per_1m": 1.25,
        "output_cost_per_1m": 5.00,
        "base_quality": 0.89,
        "max_context": 128_000,
    },
    {
        "tier": "flagship",
        "model_alias": "tier-flagship",
        "input_cost_per_1m": 5.00,
        "output_cost_per_1m": 20.00,
        "base_quality": 0.96,
        "max_context": 200_000,
    },
]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "score_task_complexity",
        "description": (
            "Score a single request's complexity (0..1) and recommend a minimum "
            "model tier from token volume and task signals."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_tokens": {"type": "number", "minimum": 0},
                "expected_output_tokens": {"type": "number", "minimum": 0},
                "reasoning_steps": {"type": "integer", "minimum": 0, "default": 1},
                "tool_calls": {"type": "integer", "minimum": 0, "default": 0},
                "requires_code": {"type": "boolean", "default": False},
                "requires_math": {"type": "boolean", "default": False},
                "requires_strict_json": {"type": "boolean", "default": False},
                "high_stakes": {"type": "boolean", "default": False},
            },
            "required": ["input_tokens", "expected_output_tokens"],
        },
    },
    {
        "name": "route_request_batch",
        "description": (
            "Assign a batch of requests across nano, mid, and flagship tiers "
            "subject to quality floors and an optional total budget cap."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "requests": {"type": "array", "items": {"type": "object"}},
                "total_budget_usd": {"type": "number", "minimum": 0},
                "nano_max_complexity": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.35},
                "mid_max_complexity": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.72},
                "tiers": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["requests"],
        },
    },
    {
        "name": "compute_pareto_frontier",
        "description": (
            "Sweep complexity routing thresholds to identify Pareto-optimal "
            "cost-vs-quality trade-offs compared to an all-flagship baseline."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "requests": {"type": "array", "items": {"type": "object"}},
                "tiers": {"type": "array", "items": {"type": "object"}},
                "grid_steps": {"type": "integer", "minimum": 3, "maximum": 10, "default": 5},
            },
            "required": ["requests"],
        },
    },
    {
        "name": "generate_routing_policy",
        "description": (
            "Generate a declarative budget-aware routing policy with complexity "
            "bands, budget-pressure overrides, and fallback rules."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "monthly_budget_usd": {"type": "number", "exclusiveMinimum": 0},
                "target_avg_quality": {"type": "number", "minimum": 0.5, "maximum": 0.99, "default": 0.88},
                "nano_max_complexity": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.35},
                "mid_max_complexity": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.72},
                "tiers": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["monthly_budget_usd"],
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


def _tier_cost(tier: dict[str, Any], in_tok: float, out_tok: float) -> float:
    return (in_tok / 1_000_000.0) * float(tier["input_cost_per_1m"]) + (out_tok / 1_000_000.0) * float(tier["output_cost_per_1m"])


def _effective_quality(tier: dict[str, Any], complexity: float) -> float:
    base_q = float(tier["base_quality"])
    name = str(tier["tier"])
    if name == "nano":
        penalty = max(0.0, complexity - 0.30) * 0.42
    elif name == "mid":
        penalty = max(0.0, complexity - 0.65) * 0.25
    else:
        penalty = max(0.0, complexity - 0.90) * 0.08
    return max(0.1, min(1.0, base_q - penalty))


def score_task_complexity(
    input_tokens: float,
    expected_output_tokens: float,
    reasoning_steps: int = 1,
    tool_calls: int = 0,
    requires_code: bool = False,
    requires_math: bool = False,
    requires_strict_json: bool = False,
    high_stakes: bool = False,
) -> dict[str, Any]:
    """Compute a normalized complexity score (0..1) and signal breakdown."""
    in_tok = _num(input_tokens, "input_tokens", minimum=0.0)
    out_tok = _num(expected_output_tokens, "expected_output_tokens", minimum=0.0)
    steps = max(0, int(_num(reasoning_steps, "reasoning_steps", minimum=0)))
    tools = max(0, int(_num(tool_calls, "tool_calls", minimum=0)))

    total_tok = in_tok + out_tok
    ctx_score = min(0.24, math.log1p(total_tok / 500.0) * 0.07)
    reasoning_score = min(0.26, max(0, steps - 1) * 0.05)
    tool_score = min(0.16, tools * 0.04)
    flag_score = (
        (0.12 if requires_code else 0.0)
        + (0.12 if requires_math else 0.0)
        + (0.04 if requires_strict_json else 0.0)
        + (0.14 if high_stakes else 0.0)
    )
    score = max(0.0, min(1.0, ctx_score + reasoning_score + tool_score + flag_score))

    if score <= 0.35 and not high_stakes:
        suggested_tier = "nano"
    elif score <= 0.72:
        suggested_tier = "mid"
    else:
        suggested_tier = "flagship"

    return {
        "plugin_id": PLUGIN_ID,
        "complexity_score": round(score, 4),
        "suggested_tier": suggested_tier,
        "components": {
            "context_weight": round(ctx_score, 4),
            "reasoning_weight": round(reasoning_score, 4),
            "tool_weight": round(tool_score, 4),
            "capability_flags": round(flag_score, 4),
        },
    }


def _normalize_tiers(tiers: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    raw = tiers if tiers else DEFAULT_TIERS
    if not raw:
        raise ValueError("'tiers' must be non-empty.")
    ordered = sorted(raw, key=lambda t: float(t["input_cost_per_1m"]) + float(t["output_cost_per_1m"]))
    return ordered


def route_request_batch(
    requests: list[dict[str, Any]],
    total_budget_usd: float | None = None,
    nano_max_complexity: float = 0.35,
    mid_max_complexity: float = 0.72,
    tiers: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Assign each request to a model tier with quality-floor and budget enforcement."""
    if not isinstance(requests, list) or not requests:
        raise ValueError("'requests' must be a non-empty list.")
    nano_cap = _num(nano_max_complexity, "nano_max_complexity", minimum=0.0, maximum=1.0)
    mid_cap = _num(mid_max_complexity, "mid_max_complexity", minimum=nano_cap, maximum=1.0)
    catalog = _normalize_tiers(tiers)
    budget = _num(total_budget_usd, "total_budget_usd", minimum=0.0) if total_budget_usd is not None else None
    remaining_budget = budget

    assignments: list[dict[str, Any]] = []
    tier_counts = {str(t["tier"]): 0 for t in catalog}
    total_cost = 0.0
    flagship_baseline_cost = 0.0
    quality_sum = 0.0
    downgraded_for_budget = 0
    quality_floor_violations = 0

    for idx, req in enumerate(requests):
        if not isinstance(req, dict):
            raise ValueError(f"requests[{idx}] must be an object.")
        req_id = str(req.get("id", f"req_{idx}"))
        in_tok = _num(req.get("input_tokens", 0.0), f"requests[{idx}].input_tokens", minimum=0.0)
        out_tok = _num(req.get("expected_output_tokens", req.get("output_tokens", 0.0)), f"requests[{idx}].output_tokens", minimum=0.0)
        quality_floor = _num(req.get("min_quality", 0.0), f"requests[{idx}].min_quality", minimum=0.0, maximum=1.0)

        if "complexity" in req and req["complexity"] is not None:
            complexity = _num(req["complexity"], f"requests[{idx}].complexity", minimum=0.0, maximum=1.0)
        else:
            scored = score_task_complexity(
                input_tokens=in_tok,
                expected_output_tokens=out_tok,
                reasoning_steps=int(req.get("reasoning_steps", 1)),
                tool_calls=int(req.get("tool_calls", 0)),
                requires_code=bool(req.get("requires_code", False)),
                requires_math=bool(req.get("requires_math", False)),
                requires_strict_json=bool(req.get("requires_strict_json", False)),
                high_stakes=bool(req.get("high_stakes", False)),
            )
            complexity = scored["complexity_score"]

        # Context fit filter
        total_tok = in_tok + out_tok
        ctx_fitting = [t for t in catalog if float(t.get("max_context", 1_000_000)) >= total_tok] or [catalog[-1]]

        # Initial desired tier from complexity thresholds
        if complexity <= nano_cap:
            desired_idx = 0
        elif complexity <= mid_cap:
            desired_idx = min(1, len(ctx_fitting) - 1)
        else:
            desired_idx = len(ctx_fitting) - 1

        # Upgrade if quality floor is unmet
        selected_idx = desired_idx
        while selected_idx < len(ctx_fitting) - 1 and _effective_quality(ctx_fitting[selected_idx], complexity) < quality_floor:
            selected_idx += 1

        chosen = ctx_fitting[selected_idx]
        chosen_cost = _tier_cost(chosen, in_tok, out_tok)

        # Downgrade if remaining budget cannot afford chosen tier
        if remaining_budget is not None and chosen_cost > remaining_budget:
            while selected_idx > 0 and _tier_cost(ctx_fitting[selected_idx], in_tok, out_tok) > remaining_budget:
                selected_idx -= 1
            if ctx_fitting[selected_idx]["tier"] != chosen["tier"]:
                downgraded_for_budget += 1
            chosen = ctx_fitting[selected_idx]
            chosen_cost = _tier_cost(chosen, in_tok, out_tok)

        eff_q = _effective_quality(chosen, complexity)
        if eff_q < quality_floor - 1e-9:
            quality_floor_violations += 1

        flagship_cost = _tier_cost(catalog[-1], in_tok, out_tok)
        flagship_baseline_cost += flagship_cost
        total_cost += chosen_cost
        quality_sum += eff_q
        tier_counts[str(chosen["tier"])] = tier_counts.get(str(chosen["tier"]), 0) + 1
        if remaining_budget is not None:
            remaining_budget = max(0.0, remaining_budget - chosen_cost)

        assignments.append(
            {
                "id": req_id,
                "complexity": round(complexity, 4),
                "assigned_tier": chosen["tier"],
                "model_alias": chosen.get("model_alias", chosen["tier"]),
                "estimated_cost_usd": round(chosen_cost, 6),
                "estimated_quality": round(eff_q, 4),
                "savings_vs_flagship_usd": round(flagship_cost - chosen_cost, 6),
            }
        )

    savings = flagship_baseline_cost - total_cost
    savings_pct = (savings / flagship_baseline_cost * 100.0) if flagship_baseline_cost > 0 else 0.0
    return {
        "plugin_id": PLUGIN_ID,
        "requests_routed": len(requests),
        "tier_distribution": tier_counts,
        "flagship_baseline_cost_usd": round(flagship_baseline_cost, 4),
        "total_routed_cost_usd": round(total_cost, 4),
        "total_savings_usd": round(savings, 4),
        "savings_pct": round(savings_pct, 2),
        "avg_estimated_quality": round(quality_sum / len(requests), 4),
        "downgraded_for_budget": downgraded_for_budget,
        "quality_floor_violations": quality_floor_violations,
        "remaining_budget_usd": round(remaining_budget, 4) if remaining_budget is not None else None,
        "assignments": assignments,
    }


def compute_pareto_frontier(
    requests: list[dict[str, Any]],
    tiers: list[dict[str, Any]] | None = None,
    grid_steps: int = 5,
) -> dict[str, Any]:
    """Sweep routing thresholds and extract Pareto-optimal cost/quality points."""
    if not isinstance(requests, list) or not requests:
        raise ValueError("'requests' must be a non-empty list.")
    steps = max(3, min(10, int(grid_steps)))
    evaluated: list[dict[str, Any]] = []

    for i in range(steps):
        nano_t = round(0.15 + (0.45 * i / (steps - 1)), 2)
        for j in range(steps):
            mid_t = round(max(nano_t + 0.05, 0.45 + (0.45 * j / (steps - 1))), 2)
            mid_t = min(1.0, mid_t)
            res = route_request_batch(
                requests=requests,
                nano_max_complexity=nano_t,
                mid_max_complexity=mid_t,
                tiers=tiers,
            )
            evaluated.append(
                {
                    "nano_max_complexity": nano_t,
                    "mid_max_complexity": mid_t,
                    "total_cost_usd": res["total_routed_cost_usd"],
                    "avg_quality": res["avg_estimated_quality"],
                    "savings_pct": res["savings_pct"],
                }
            )

    # Extract non-dominated frontier (lower cost and higher or equal quality)
    frontier: list[dict[str, Any]] = []
    for pt in evaluated:
        dominated = any(
            (other["total_cost_usd"] <= pt["total_cost_usd"] and other["avg_quality"] >= pt["avg_quality"])
            and (other["total_cost_usd"] < pt["total_cost_usd"] or other["avg_quality"] > pt["avg_quality"])
            for other in evaluated
        )
        if not dominated and pt not in frontier:
            frontier.append(pt)

    frontier.sort(key=lambda item: item["total_cost_usd"])
    return {
        "plugin_id": PLUGIN_ID,
        "policies_evaluated": len(evaluated),
        "pareto_count": len(frontier),
        "pareto_frontier": frontier,
    }


def generate_routing_policy(
    monthly_budget_usd: float,
    target_avg_quality: float = 0.88,
    nano_max_complexity: float = 0.35,
    mid_max_complexity: float = 0.72,
    tiers: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Generate a declarative tier-routing rule specification."""
    budget = _num(monthly_budget_usd, "monthly_budget_usd", minimum=0.01)
    quality = _num(target_avg_quality, "target_avg_quality", minimum=0.5, maximum=0.99)
    nano_cap = _num(nano_max_complexity, "nano_max_complexity", minimum=0.0, maximum=1.0)
    mid_cap = _num(mid_max_complexity, "mid_max_complexity", minimum=nano_cap, maximum=1.0)
    catalog = _normalize_tiers(tiers)

    return {
        "plugin_id": PLUGIN_ID,
        "monthly_budget_usd": round(budget, 2),
        "target_avg_quality": quality,
        "tiers": [t["tier"] for t in catalog],
        "complexity_rules": [
            {"band": "simple", "max_complexity": nano_cap, "target_tier": catalog[0]["tier"]},
            {"band": "standard", "max_complexity": mid_cap, "target_tier": catalog[min(1, len(catalog) - 1)]["tier"]},
            {"band": "complex", "max_complexity": 1.0, "target_tier": catalog[-1]["tier"]},
        ],
        "budget_guardrails": [
            {"remaining_pct_lte": 30, "action": "tighten_nano_threshold", "delta": 0.10},
            {"remaining_pct_lte": 15, "action": "cap_flagship_to_high_stakes_only"},
            {"remaining_pct_lte": 5, "action": "route_non_critical_to_nano_with_queue"},
        ],
        "fallback_order": [t["tier"] for t in reversed(catalog)],
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "score_task_complexity":
        return score_task_complexity(
            input_tokens=args.get("input_tokens", 0),
            expected_output_tokens=args.get("expected_output_tokens", 0),
            reasoning_steps=int(args.get("reasoning_steps", 1)),
            tool_calls=int(args.get("tool_calls", 0)),
            requires_code=bool(args.get("requires_code", False)),
            requires_math=bool(args.get("requires_math", False)),
            requires_strict_json=bool(args.get("requires_strict_json", False)),
            high_stakes=bool(args.get("high_stakes", False)),
        )
    if name == "route_request_batch":
        return route_request_batch(
            requests=args.get("requests", []),
            total_budget_usd=args.get("total_budget_usd"),
            nano_max_complexity=float(args.get("nano_max_complexity", 0.35)),
            mid_max_complexity=float(args.get("mid_max_complexity", 0.72)),
            tiers=args.get("tiers"),
        )
    if name == "compute_pareto_frontier":
        return compute_pareto_frontier(
            requests=args.get("requests", []),
            tiers=args.get("tiers"),
            grid_steps=int(args.get("grid_steps", 5)),
        )
    if name == "generate_routing_policy":
        return generate_routing_policy(
            monthly_budget_usd=args.get("monthly_budget_usd", 0),
            target_avg_quality=float(args.get("target_avg_quality", 0.88)),
            nano_max_complexity=float(args.get("nano_max_complexity", 0.35)),
            mid_max_complexity=float(args.get("mid_max_complexity", 0.72)),
            tiers=args.get("tiers"),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="Budget-Aware Model Tier Routing Planner CLI")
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
