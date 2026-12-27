"""AI Feature Productivity & Payback Modeler (superai-ai-roi-calculator).

Pure Python 3.12 stdlib MCP plugin modeling hours saved versus build,
inference, and maintenance TCO, computing NPV, payback month, ROI %, and
sensitivity tables.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-ai-roi-calculator"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "compute_ai_roi",
        "description": (
            "Model AI feature productivity benefit versus build, inference, and "
            "maintenance TCO, returning NPV, payback month, and ROI %."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "users": {"type": "number", "exclusiveMinimum": 0},
                "hours_saved_per_user_month": {"type": "number", "minimum": 0},
                "blended_hourly_rate_usd": {"type": "number", "minimum": 0},
                "build_cost_usd": {"type": "number", "minimum": 0},
                "monthly_inference_cost_usd": {"type": "number", "minimum": 0, "default": 0.0},
                "monthly_maintenance_usd": {"type": "number", "minimum": 0, "default": 0.0},
                "adoption_rate": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.75},
                "ramp_months": {"type": "integer", "minimum": 1, "default": 3},
                "annual_discount_rate_pct": {"type": "number", "minimum": 0, "maximum": 40, "default": 8.0},
                "horizon_months": {"type": "integer", "minimum": 1, "maximum": 60, "default": 12},
            },
            "required": ["users", "hours_saved_per_user_month", "blended_hourly_rate_usd", "build_cost_usd"],
        },
    },
    {
        "name": "run_roi_sensitivity",
        "description": (
            "Sweep adoption rates and hours-saved multipliers to generate a 2D "
            "ROI and NPV sensitivity grid."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "users": {"type": "number", "exclusiveMinimum": 0},
                "hours_saved_per_user_month": {"type": "number", "minimum": 0},
                "blended_hourly_rate_usd": {"type": "number", "minimum": 0},
                "build_cost_usd": {"type": "number", "minimum": 0},
                "monthly_inference_cost_usd": {"type": "number", "minimum": 0, "default": 0.0},
                "monthly_maintenance_usd": {"type": "number", "minimum": 0, "default": 0.0},
                "adoption_rates": {"type": "array", "items": {"type": "number"}},
                "benefit_multipliers": {"type": "array", "items": {"type": "number"}},
                "horizon_months": {"type": "integer", "minimum": 1, "maximum": 60, "default": 12},
            },
            "required": ["users", "hours_saved_per_user_month", "blended_hourly_rate_usd", "build_cost_usd"],
        },
    },
    {
        "name": "compare_ai_initiatives",
        "description": (
            "Evaluate and rank multiple candidate AI initiatives by NPV, ROI %, "
            "and payback month."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "initiatives": {"type": "array", "items": {"type": "object"}},
                "horizon_months": {"type": "integer", "minimum": 1, "maximum": 60, "default": 12},
                "build_budget_usd": {"type": "number", "minimum": 0},
            },
            "required": ["initiatives"],
        },
    },
    {
        "name": "solve_breakeven_adoption",
        "description": (
            "Solve the minimum steady-state adoption rate required to break even "
            "over a target horizon."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "users": {"type": "number", "exclusiveMinimum": 0},
                "hours_saved_per_user_month": {"type": "number", "exclusiveMinimum": 0},
                "blended_hourly_rate_usd": {"type": "number", "exclusiveMinimum": 0},
                "build_cost_usd": {"type": "number", "minimum": 0},
                "monthly_inference_cost_usd": {"type": "number", "minimum": 0, "default": 0.0},
                "monthly_maintenance_usd": {"type": "number", "minimum": 0, "default": 0.0},
                "horizon_months": {"type": "integer", "minimum": 1, "maximum": 60, "default": 12},
            },
            "required": ["users", "hours_saved_per_user_month", "blended_hourly_rate_usd", "build_cost_usd"],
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


def compute_ai_roi(
    users: float,
    hours_saved_per_user_month: float,
    blended_hourly_rate_usd: float,
    build_cost_usd: float,
    monthly_inference_cost_usd: float = 0.0,
    monthly_maintenance_usd: float = 0.0,
    adoption_rate: float = 0.75,
    ramp_months: int = 3,
    annual_discount_rate_pct: float = 8.0,
    horizon_months: int = 12,
) -> dict[str, Any]:
    """Compute AI feature cash flows, NPV, ROI %, and payback month."""
    n_users = _num(users, "users", strict_pos=True)
    hrs = _num(hours_saved_per_user_month, "hours_saved_per_user_month", minimum=0.0)
    rate = _num(blended_hourly_rate_usd, "blended_hourly_rate_usd", minimum=0.0)
    build = _num(build_cost_usd, "build_cost_usd", minimum=0.0)
    inf_cost = _num(monthly_inference_cost_usd, "monthly_inference_cost_usd", minimum=0.0)
    maint = _num(monthly_maintenance_usd, "monthly_maintenance_usd", minimum=0.0)
    adopt = _num(adoption_rate, "adoption_rate", minimum=0.0, maximum=1.0)
    ramp = max(1, int(_num(ramp_months, "ramp_months", minimum=1)))
    ann_disc = _num(annual_discount_rate_pct, "annual_discount_rate_pct", minimum=0.0, maximum=40.0) / 100.0
    horizon = int(_num(horizon_months, "horizon_months", minimum=1, maximum=60))

    monthly_disc = (1.0 + ann_disc) ** (1.0 / 12.0) - 1.0
    full_monthly_value = n_users * hrs * rate

    cumulative_cash = -build
    npv = -build
    total_benefit = 0.0
    total_tco = build
    payback_month: int | None = 0 if build == 0 else None
    timeline: list[dict[str, Any]] = []

    for m in range(1, horizon + 1):
        ramp_factor = min(1.0, m / ramp)
        active_adopt = adopt * ramp_factor
        gross_benefit = full_monthly_value * active_adopt
        recurring_cost = inf_cost * ramp_factor + maint
        net_cash = gross_benefit - recurring_cost

        cumulative_cash += net_cash
        npv += net_cash / ((1.0 + monthly_disc) ** m)
        total_benefit += gross_benefit
        total_tco += recurring_cost
        if payback_month is None and cumulative_cash >= 0.0:
            payback_month = m

        timeline.append(
            {
                "month": m,
                "active_adoption_pct": round(active_adopt * 100.0, 1),
                "gross_benefit_usd": round(gross_benefit, 2),
                "recurring_cost_usd": round(recurring_cost, 2),
                "net_cash_flow_usd": round(net_cash, 2),
                "cumulative_net_usd": round(cumulative_cash, 2),
            }
        )

    net_profit = total_benefit - total_tco
    roi_pct = (net_profit / total_tco * 100.0) if total_tco > 0 else 0.0
    return {
        "plugin_id": PLUGIN_ID,
        "horizon_months": horizon,
        "total_benefit_usd": round(total_benefit, 2),
        "total_tco_usd": round(total_tco, 2),
        "net_profit_usd": round(net_profit, 2),
        "roi_pct": round(roi_pct, 2),
        "npv_usd": round(npv, 2),
        "payback_month": payback_month,
        "timeline": timeline,
    }


def run_roi_sensitivity(
    users: float,
    hours_saved_per_user_month: float,
    blended_hourly_rate_usd: float,
    build_cost_usd: float,
    monthly_inference_cost_usd: float = 0.0,
    monthly_maintenance_usd: float = 0.0,
    adoption_rates: list[float] | None = None,
    benefit_multipliers: list[float] | None = None,
    horizon_months: int = 12,
) -> dict[str, Any]:
    """Generate a 2D ROI and NPV sensitivity matrix."""
    a_rates = adoption_rates if adoption_rates else [0.25, 0.5, 0.75, 1.0]
    b_mults = benefit_multipliers if benefit_multipliers else [0.6, 0.8, 1.0, 1.2]

    grid: list[dict[str, Any]] = []
    positive_cells = 0
    for ar in a_rates:
        row: list[dict[str, Any]] = []
        for bm in b_mults:
            res = compute_ai_roi(
                users=users,
                hours_saved_per_user_month=hours_saved_per_user_month * float(bm),
                blended_hourly_rate_usd=blended_hourly_rate_usd,
                build_cost_usd=build_cost_usd,
                monthly_inference_cost_usd=monthly_inference_cost_usd,
                monthly_maintenance_usd=monthly_maintenance_usd,
                adoption_rate=float(ar),
                horizon_months=horizon_months,
            )
            if res["npv_usd"] > 0:
                positive_cells += 1
            row.append(
                {
                    "benefit_multiplier": float(bm),
                    "roi_pct": res["roi_pct"],
                    "npv_usd": res["npv_usd"],
                    "payback_month": res["payback_month"],
                }
            )
        grid.append({"adoption_rate": float(ar), "cells": row})

    return {
        "plugin_id": PLUGIN_ID,
        "positive_npv_scenarios": positive_cells,
        "total_scenarios": len(a_rates) * len(b_mults),
        "grid": grid,
    }


def compare_ai_initiatives(
    initiatives: list[dict[str, Any]],
    horizon_months: int = 12,
    build_budget_usd: float | None = None,
) -> dict[str, Any]:
    """Rank candidate AI initiatives by NPV and ROI %."""
    if not isinstance(initiatives, list) or not initiatives:
        raise ValueError("'initiatives' must be a non-empty list.")

    ranked: list[dict[str, Any]] = []
    for idx, init in enumerate(initiatives):
        name = str(init.get("name", f"initiative_{idx + 1}"))
        build = _num(init.get("build_cost_usd", 0.0), f"{name}.build_cost_usd", minimum=0.0)
        res = compute_ai_roi(
            users=init["users"],
            hours_saved_per_user_month=init["hours_saved_per_user_month"],
            blended_hourly_rate_usd=init["blended_hourly_rate_usd"],
            build_cost_usd=build,
            monthly_inference_cost_usd=float(init.get("monthly_inference_cost_usd", 0.0)),
            monthly_maintenance_usd=float(init.get("monthly_maintenance_usd", 0.0)),
            adoption_rate=float(init.get("adoption_rate", 0.75)),
            horizon_months=horizon_months,
        )
        within_budget = True if build_budget_usd is None else (build <= float(build_budget_usd))
        ranked.append(
            {
                "name": name,
                "build_cost_usd": round(build, 2),
                "within_budget": within_budget,
                "npv_usd": res["npv_usd"],
                "roi_pct": res["roi_pct"],
                "payback_month": res["payback_month"],
            }
        )

    ranked.sort(key=lambda item: (item["within_budget"], item["npv_usd"]), reverse=True)
    return {"plugin_id": PLUGIN_ID, "top_pick": ranked[0]["name"], "ranked": ranked}


def solve_breakeven_adoption(
    users: float,
    hours_saved_per_user_month: float,
    blended_hourly_rate_usd: float,
    build_cost_usd: float,
    monthly_inference_cost_usd: float = 0.0,
    monthly_maintenance_usd: float = 0.0,
    horizon_months: int = 12,
) -> dict[str, Any]:
    """Compute minimum steady-state adoption rate to break even over horizon."""
    n_users = _num(users, "users", strict_pos=True)
    hrs = _num(hours_saved_per_user_month, "hours_saved_per_user_month", strict_pos=True)
    rate = _num(blended_hourly_rate_usd, "blended_hourly_rate_usd", strict_pos=True)
    build = _num(build_cost_usd, "build_cost_usd", minimum=0.0)
    inf_cost = _num(monthly_inference_cost_usd, "monthly_inference_cost_usd", minimum=0.0)
    maint = _num(monthly_maintenance_usd, "monthly_maintenance_usd", minimum=0.0)
    horizon = int(_num(horizon_months, "horizon_months", minimum=1, maximum=60))

    total_cost = build + (inf_cost + maint) * horizon
    full_value = n_users * hrs * rate * horizon
    req_adoption = total_cost / full_value if full_value > 0 else 1.0
    return {
        "plugin_id": PLUGIN_ID,
        "horizon_months": horizon,
        "total_horizon_cost_usd": round(total_cost, 2),
        "max_possible_benefit_usd": round(full_value, 2),
        "breakeven_adoption_pct": round(req_adoption * 100.0, 2),
        "feasible": req_adoption <= 1.0,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "compute_ai_roi":
        return compute_ai_roi(
            users=args.get("users", 0),
            hours_saved_per_user_month=args.get("hours_saved_per_user_month", 0),
            blended_hourly_rate_usd=args.get("blended_hourly_rate_usd", 0),
            build_cost_usd=args.get("build_cost_usd", 0),
            monthly_inference_cost_usd=float(args.get("monthly_inference_cost_usd", 0.0)),
            monthly_maintenance_usd=float(args.get("monthly_maintenance_usd", 0.0)),
            adoption_rate=float(args.get("adoption_rate", 0.75)),
            ramp_months=int(args.get("ramp_months", 3)),
            annual_discount_rate_pct=float(args.get("annual_discount_rate_pct", 8.0)),
            horizon_months=int(args.get("horizon_months", 12)),
        )
    if name == "run_roi_sensitivity":
        return run_roi_sensitivity(
            users=args.get("users", 0),
            hours_saved_per_user_month=args.get("hours_saved_per_user_month", 0),
            blended_hourly_rate_usd=args.get("blended_hourly_rate_usd", 0),
            build_cost_usd=args.get("build_cost_usd", 0),
            monthly_inference_cost_usd=float(args.get("monthly_inference_cost_usd", 0.0)),
            monthly_maintenance_usd=float(args.get("monthly_maintenance_usd", 0.0)),
            adoption_rates=args.get("adoption_rates"),
            benefit_multipliers=args.get("benefit_multipliers"),
            horizon_months=int(args.get("horizon_months", 12)),
        )
    if name == "compare_ai_initiatives":
        return compare_ai_initiatives(
            initiatives=args.get("initiatives", []),
            horizon_months=int(args.get("horizon_months", 12)),
            build_budget_usd=args.get("build_budget_usd"),
        )
    if name == "solve_breakeven_adoption":
        return solve_breakeven_adoption(
            users=args.get("users", 0),
            hours_saved_per_user_month=args.get("hours_saved_per_user_month", 0),
            blended_hourly_rate_usd=args.get("blended_hourly_rate_usd", 0),
            build_cost_usd=args.get("build_cost_usd", 0),
            monthly_inference_cost_usd=float(args.get("monthly_inference_cost_usd", 0.0)),
            monthly_maintenance_usd=float(args.get("monthly_maintenance_usd", 0.0)),
            horizon_months=int(args.get("horizon_months", 12)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="AI Feature Productivity & Payback Modeler CLI")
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
