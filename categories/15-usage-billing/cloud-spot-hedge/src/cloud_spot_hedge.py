"""Spot vs On-Demand Fallback Cost Modeler (superai-cloud-spot-hedge).

Pure Python 3.12 stdlib MCP plugin modeling spot preemption rates, checkpoint
overhead, and automatic on-demand fallback mixes to compute risk-adjusted
effective compute costs.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-cloud-spot-hedge"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "model_effective_spot_cost",
        "description": (
            "Compute risk-adjusted effective cost per useful GPU/CPU hour on spot "
            "instances including checkpoint overhead, lost work, and restart time."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "spot_hourly_usd": {"type": "number", "minimum": 0},
                "on_demand_hourly_usd": {"type": "number", "exclusiveMinimum": 0},
                "preemptions_per_hour": {"type": "number", "minimum": 0, "default": 0.1},
                "checkpoint_interval_minutes": {"type": "number", "exclusiveMinimum": 0, "default": 15.0},
                "checkpoint_write_minutes": {"type": "number", "minimum": 0, "default": 0.5},
                "restart_minutes": {"type": "number", "minimum": 0, "default": 3.0},
            },
            "required": ["spot_hourly_usd", "on_demand_hourly_usd"],
        },
    },
    {
        "name": "optimize_hedge_mix",
        "description": (
            "Sweep spot vs on-demand ratios to minimize risk-adjusted hourly "
            "fleet cost under a minimum availability target."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "spot_hourly_usd": {"type": "number", "minimum": 0},
                "on_demand_hourly_usd": {"type": "number", "exclusiveMinimum": 0},
                "preemptions_per_hour": {"type": "number", "minimum": 0, "default": 0.1},
                "checkpoint_interval_minutes": {"type": "number", "exclusiveMinimum": 0, "default": 15.0},
                "checkpoint_write_minutes": {"type": "number", "minimum": 0, "default": 0.5},
                "restart_minutes": {"type": "number", "minimum": 0, "default": 3.0},
                "min_on_demand_share": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.2},
                "fleet_size": {"type": "integer", "minimum": 1, "default": 10},
                "hours_per_month": {"type": "number", "minimum": 1, "maximum": 744, "default": 730},
            },
            "required": ["spot_hourly_usd", "on_demand_hourly_usd"],
        },
    },
    {
        "name": "compare_checkpoint_intervals",
        "description": (
            "Compare candidate checkpoint intervals balancing periodic snapshot "
            "cost against wasted work on preemption."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "spot_hourly_usd": {"type": "number", "minimum": 0},
                "on_demand_hourly_usd": {"type": "number", "exclusiveMinimum": 0},
                "preemptions_per_hour": {"type": "number", "minimum": 0},
                "intervals_minutes": {"type": "array", "items": {"type": "number"}},
                "checkpoint_write_minutes": {"type": "number", "minimum": 0, "default": 0.5},
                "restart_minutes": {"type": "number", "minimum": 0, "default": 3.0},
            },
            "required": ["spot_hourly_usd", "on_demand_hourly_usd", "preemptions_per_hour"],
        },
    },
    {
        "name": "solve_breakeven_preemption",
        "description": (
            "Solve the maximum hourly preemption rate at which spot instances "
            "remain cheaper than on-demand pricing."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "spot_hourly_usd": {"type": "number", "minimum": 0},
                "on_demand_hourly_usd": {"type": "number", "exclusiveMinimum": 0},
                "checkpoint_interval_minutes": {"type": "number", "exclusiveMinimum": 0, "default": 15.0},
                "checkpoint_write_minutes": {"type": "number", "minimum": 0, "default": 0.5},
                "restart_minutes": {"type": "number", "minimum": 0, "default": 3.0},
            },
            "required": ["spot_hourly_usd", "on_demand_hourly_usd"],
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


def model_effective_spot_cost(
    spot_hourly_usd: float,
    on_demand_hourly_usd: float,
    preemptions_per_hour: float = 0.1,
    checkpoint_interval_minutes: float = 15.0,
    checkpoint_write_minutes: float = 0.5,
    restart_minutes: float = 3.0,
) -> dict[str, Any]:
    """Compute effective cost per useful hour on spot instances."""
    spot = _num(spot_hourly_usd, "spot_hourly_usd", minimum=0.0)
    od = _num(on_demand_hourly_usd, "on_demand_hourly_usd", strict_pos=True)
    lam = _num(preemptions_per_hour, "preemptions_per_hour", minimum=0.0)
    ckpt_int = _num(checkpoint_interval_minutes, "checkpoint_interval_minutes", strict_pos=True)
    ckpt_write = _num(checkpoint_write_minutes, "checkpoint_write_minutes", minimum=0.0)
    restart = _num(restart_minutes, "restart_minutes", minimum=0.0)

    ckpt_overhead_frac = min(0.95, ckpt_write / ckpt_int)
    avg_lost_work_hrs = (ckpt_int / 2.0) / 60.0
    restart_hrs = restart / 60.0
    preemption_loss_frac = lam * (avg_lost_work_hrs + restart_hrs)
    useful_fraction = max(0.0, 1.0 - ckpt_overhead_frac - preemption_loss_frac)

    if useful_fraction <= 0.0:
        eff_spot_cost = None
        fallback_needed = True
        savings_pct = -100.0
    else:
        # Assume interrupted tail falls back to on-demand proportionally.
        eff_spot_cost = spot / useful_fraction
        fallback_needed = eff_spot_cost >= od
        savings_pct = ((od - eff_spot_cost) / od) * 100.0

    return {
        "plugin_id": PLUGIN_ID,
        "nominal_spot_hourly_usd": round(spot, 4),
        "on_demand_hourly_usd": round(od, 4),
        "checkpoint_overhead_pct": round(ckpt_overhead_frac * 100.0, 2),
        "preemption_loss_pct": round(preemption_loss_frac * 100.0, 2),
        "useful_compute_efficiency_pct": round(useful_fraction * 100.0, 2),
        "effective_spot_hourly_usd": round(eff_spot_cost, 4) if eff_spot_cost is not None else None,
        "savings_vs_on_demand_pct": round(savings_pct, 2),
        "prefer_on_demand_fallback": fallback_needed,
    }


def optimize_hedge_mix(
    spot_hourly_usd: float,
    on_demand_hourly_usd: float,
    preemptions_per_hour: float = 0.1,
    checkpoint_interval_minutes: float = 15.0,
    checkpoint_write_minutes: float = 0.5,
    restart_minutes: float = 3.0,
    min_on_demand_share: float = 0.2,
    fleet_size: int = 10,
    hours_per_month: float = 730.0,
) -> dict[str, Any]:
    """Recommend spot vs on-demand hedge ratio respecting min_on_demand_share."""
    min_od = _num(min_on_demand_share, "min_on_demand_share", minimum=0.0, maximum=1.0)
    fleet = int(_num(fleet_size, "fleet_size", minimum=1))
    hours = _num(hours_per_month, "hours_per_month", minimum=1.0, maximum=744.0)
    od_rate = _num(on_demand_hourly_usd, "on_demand_hourly_usd", strict_pos=True)

    spot_model = model_effective_spot_cost(
        spot_hourly_usd=spot_hourly_usd,
        on_demand_hourly_usd=od_rate,
        preemptions_per_hour=preemptions_per_hour,
        checkpoint_interval_minutes=checkpoint_interval_minutes,
        checkpoint_write_minutes=checkpoint_write_minutes,
        restart_minutes=restart_minutes,
    )
    eff_spot = spot_model["effective_spot_hourly_usd"]

    if eff_spot is None or eff_spot >= od_rate:
        opt_od_share = 1.0
        blended = od_rate
    else:
        opt_od_share = min_od
        blended = opt_od_share * od_rate + (1.0 - opt_od_share) * eff_spot

    all_od_monthly = fleet * od_rate * hours
    mixed_monthly = fleet * blended * hours
    savings = all_od_monthly - mixed_monthly
    return {
        "plugin_id": PLUGIN_ID,
        "recommended_on_demand_share": round(opt_od_share, 2),
        "recommended_spot_share": round(1.0 - opt_od_share, 2),
        "blended_effective_hourly_usd": round(blended, 4),
        "all_on_demand_monthly_usd": round(all_od_monthly, 2),
        "hedged_monthly_usd": round(mixed_monthly, 2),
        "monthly_savings_usd": round(savings, 2),
        "savings_pct": round((savings / all_od_monthly * 100.0), 2) if all_od_monthly > 0 else 0.0,
        "spot_efficiency_detail": spot_model,
    }


def compare_checkpoint_intervals(
    spot_hourly_usd: float,
    on_demand_hourly_usd: float,
    preemptions_per_hour: float,
    intervals_minutes: list[float] | None = None,
    checkpoint_write_minutes: float = 0.5,
    restart_minutes: float = 3.0,
) -> dict[str, Any]:
    """Compare effective spot cost across candidate checkpoint intervals."""
    intervals = [5, 10, 15, 30, 60] if intervals_minutes is None else intervals_minutes
    if not isinstance(intervals, list) or not intervals:
        raise ValueError("'intervals_minutes' must be non-empty.")

    rows: list[dict[str, Any]] = []
    for iv in intervals:
        res = model_effective_spot_cost(
            spot_hourly_usd=spot_hourly_usd,
            on_demand_hourly_usd=on_demand_hourly_usd,
            preemptions_per_hour=preemptions_per_hour,
            checkpoint_interval_minutes=float(iv),
            checkpoint_write_minutes=checkpoint_write_minutes,
            restart_minutes=restart_minutes,
        )
        rows.append(
            {
                "interval_minutes": float(iv),
                "useful_efficiency_pct": res["useful_compute_efficiency_pct"],
                "effective_spot_hourly_usd": res["effective_spot_hourly_usd"],
                "savings_vs_on_demand_pct": res["savings_vs_on_demand_pct"],
            }
        )

    valid = [r for r in rows if r["effective_spot_hourly_usd"] is not None]
    best = min(valid, key=lambda r: r["effective_spot_hourly_usd"]) if valid else None
    return {
        "plugin_id": PLUGIN_ID,
        "optimal_interval_minutes": best["interval_minutes"] if best else None,
        "intervals": rows,
    }


def solve_breakeven_preemption(
    spot_hourly_usd: float,
    on_demand_hourly_usd: float,
    checkpoint_interval_minutes: float = 15.0,
    checkpoint_write_minutes: float = 0.5,
    restart_minutes: float = 3.0,
) -> dict[str, Any]:
    """Compute maximum preemption rate/hour where spot still beats on-demand."""
    spot = _num(spot_hourly_usd, "spot_hourly_usd", minimum=0.0)
    od = _num(on_demand_hourly_usd, "on_demand_hourly_usd", strict_pos=True)
    ckpt_int = _num(checkpoint_interval_minutes, "checkpoint_interval_minutes", strict_pos=True)
    ckpt_write = _num(checkpoint_write_minutes, "checkpoint_write_minutes", minimum=0.0)
    restart = _num(restart_minutes, "restart_minutes", minimum=0.0)

    min_eff = spot / od
    ckpt_frac = ckpt_write / ckpt_int
    loss_per_preemption = ((ckpt_int / 2.0) + restart) / 60.0
    max_loss_frac = 1.0 - ckpt_frac - min_eff
    if max_loss_frac <= 0.0 or loss_per_preemption <= 0.0:
        max_lam = 0.0
    else:
        max_lam = max_loss_frac / loss_per_preemption

    return {
        "plugin_id": PLUGIN_ID,
        "spot_to_on_demand_ratio": round(min_eff, 4),
        "max_preemptions_per_hour": round(max_lam, 4),
        "min_viable_mtbi_hours": round(1.0 / max_lam, 2) if max_lam > 0 else None,
        "viable_at_zero_preemption": max_loss_frac > 0.0,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "model_effective_spot_cost":
        return model_effective_spot_cost(
            spot_hourly_usd=args.get("spot_hourly_usd", 0),
            on_demand_hourly_usd=args.get("on_demand_hourly_usd", 0),
            preemptions_per_hour=float(args.get("preemptions_per_hour", 0.1)),
            checkpoint_interval_minutes=float(args.get("checkpoint_interval_minutes", 15.0)),
            checkpoint_write_minutes=float(args.get("checkpoint_write_minutes", 0.5)),
            restart_minutes=float(args.get("restart_minutes", 3.0)),
        )
    if name == "optimize_hedge_mix":
        return optimize_hedge_mix(
            spot_hourly_usd=args.get("spot_hourly_usd", 0),
            on_demand_hourly_usd=args.get("on_demand_hourly_usd", 0),
            preemptions_per_hour=float(args.get("preemptions_per_hour", 0.1)),
            checkpoint_interval_minutes=float(args.get("checkpoint_interval_minutes", 15.0)),
            checkpoint_write_minutes=float(args.get("checkpoint_write_minutes", 0.5)),
            restart_minutes=float(args.get("restart_minutes", 3.0)),
            min_on_demand_share=float(args.get("min_on_demand_share", 0.2)),
            fleet_size=int(args.get("fleet_size", 10)),
            hours_per_month=float(args.get("hours_per_month", 730.0)),
        )
    if name == "compare_checkpoint_intervals":
        return compare_checkpoint_intervals(
            spot_hourly_usd=args.get("spot_hourly_usd", 0),
            on_demand_hourly_usd=args.get("on_demand_hourly_usd", 0),
            preemptions_per_hour=args.get("preemptions_per_hour", 0.1),
            intervals_minutes=args.get("intervals_minutes"),
            checkpoint_write_minutes=float(args.get("checkpoint_write_minutes", 0.5)),
            restart_minutes=float(args.get("restart_minutes", 3.0)),
        )
    if name == "solve_breakeven_preemption":
        return solve_breakeven_preemption(
            spot_hourly_usd=args.get("spot_hourly_usd", 0),
            on_demand_hourly_usd=args.get("on_demand_hourly_usd", 0),
            checkpoint_interval_minutes=float(args.get("checkpoint_interval_minutes", 15.0)),
            checkpoint_write_minutes=float(args.get("checkpoint_write_minutes", 0.5)),
            restart_minutes=float(args.get("restart_minutes", 3.0)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="Spot vs On-Demand Fallback Cost Modeler CLI")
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
