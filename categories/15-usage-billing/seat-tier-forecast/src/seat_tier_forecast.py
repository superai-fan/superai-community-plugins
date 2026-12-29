"""Headcount Growth & SaaS Spend Forecaster (superai-seat-tier-forecast).

Pure Python 3.12 stdlib MCP plugin projecting 12-to-24 month SaaS license spend
under hiring curves, annual prepay discounts, step-tier cliffs, and variance bands.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-seat-tier-forecast"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "forecast_seat_spend",
        "description": (
            "Project month-by-month headcount, tier costs, step-tier cliffs, and "
            "cumulative SaaS license spend over a 1..36 month horizon."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "months": {"type": "integer", "minimum": 1, "maximum": 36, "default": 12},
                "initial_seats": {"type": "integer", "minimum": 0},
                "monthly_hires": {"type": "number", "minimum": 0, "default": 0},
                "monthly_growth_rate": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.0},
                "monthly_attrition_rate": {"type": "number", "minimum": 0, "maximum": 0.5, "default": 0.01},
                "seat_price_usd": {"type": "number", "minimum": 0, "default": 30.0},
                "tier_bands": {"type": "array", "items": {"type": "object"}},
                "annual_discount_pct": {"type": "number", "minimum": 0, "maximum": 60, "default": 0.0},
            },
            "required": ["initial_seats"],
        },
    },
    {
        "name": "compare_prepay_vs_monthly",
        "description": (
            "Compare monthly billing against annual prepay commitment including "
            "unused seat risk and true-up charges."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "initial_seats": {"type": "integer", "minimum": 1},
                "monthly_hires": {"type": "number", "minimum": 0, "default": 2},
                "monthly_seat_price_usd": {"type": "number", "minimum": 0},
                "annual_discount_pct": {"type": "number", "minimum": 0, "maximum": 60, "default": 15.0},
                "committed_seats": {"type": "integer", "minimum": 1},
                "monthly_attrition_rate": {"type": "number", "minimum": 0, "maximum": 0.5, "default": 0.01},
            },
            "required": ["initial_seats", "monthly_seat_price_usd"],
        },
    },
    {
        "name": "detect_tier_cliffs",
        "description": (
            "Identify upcoming seat thresholds where volume bands or minimum-seat "
            "commitments shift unit pricing or total monthly bill."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "current_seats": {"type": "integer", "minimum": 0},
                "projected_seats": {"type": "integer", "minimum": 0},
                "tier_bands": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["current_seats", "projected_seats", "tier_bands"],
        },
    },
    {
        "name": "build_variance_bands",
        "description": (
            "Generate conservative, base, and aggressive SaaS spend forecast bands "
            "reflecting hiring-velocity and attrition uncertainty."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "months": {"type": "integer", "minimum": 1, "maximum": 36, "default": 12},
                "initial_seats": {"type": "integer", "minimum": 0},
                "base_monthly_hires": {"type": "number", "minimum": 0},
                "hires_variance_ratio": {"type": "number", "minimum": 0, "maximum": 0.8, "default": 0.35},
                "base_attrition_rate": {"type": "number", "minimum": 0, "maximum": 0.4, "default": 0.015},
                "seat_price_usd": {"type": "number", "minimum": 0},
                "tier_bands": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["initial_seats", "base_monthly_hires", "seat_price_usd"],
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


def _unit_price_for_seats(seats: int, default_price: float, tier_bands: list[dict[str, Any]] | None) -> tuple[float, float, str]:
    if not tier_bands:
        return default_price, 0.0, "standard"
    sorted_bands = sorted(tier_bands, key=lambda b: float(b.get("min_seats", 0)))
    chosen = sorted_bands[0]
    for band in sorted_bands:
        if seats >= int(band.get("min_seats", 0)):
            chosen = band
    price = float(chosen.get("seat_price_usd", default_price))
    platform_fee = float(chosen.get("platform_fee_usd", 0.0))
    label = str(chosen.get("name", f"band_{chosen.get('min_seats', 0)}"))
    return price, platform_fee, label


def forecast_seat_spend(
    initial_seats: int,
    months: int = 12,
    monthly_hires: float = 0.0,
    monthly_growth_rate: float = 0.0,
    monthly_attrition_rate: float = 0.01,
    seat_price_usd: float = 30.0,
    tier_bands: list[dict[str, Any]] | None = None,
    annual_discount_pct: float = 0.0,
) -> dict[str, Any]:
    """Project monthly headcount, tier pricing, and cumulative SaaS spend."""
    n_months = int(_num(months, "months", minimum=1, maximum=36))
    seats_f = _num(initial_seats, "initial_seats", minimum=0)
    hires = _num(monthly_hires, "monthly_hires", minimum=0.0)
    growth = _num(monthly_growth_rate, "monthly_growth_rate", minimum=0.0, maximum=1.0)
    attrition = _num(monthly_attrition_rate, "monthly_attrition_rate", minimum=0.0, maximum=0.5)
    base_price = _num(seat_price_usd, "seat_price_usd", minimum=0.0)
    disc = _num(annual_discount_pct, "annual_discount_pct", minimum=0.0, maximum=60.0) / 100.0

    timeline: list[dict[str, Any]] = []
    cumulative = 0.0
    prev_band: str | None = None
    cliff_events: list[dict[str, Any]] = []

    for m in range(1, n_months + 1):
        if m > 1:
            seats_f = max(0.0, seats_f * (1.0 - attrition + growth) + hires)
        billed_seats = int(math.ceil(seats_f))
        unit_p, platform_fee, band_name = _unit_price_for_seats(billed_seats, base_price, tier_bands)
        eff_unit_p = unit_p * (1.0 - disc)
        monthly_cost = billed_seats * eff_unit_p + platform_fee * (1.0 - disc)
        cumulative += monthly_cost

        if prev_band is not None and band_name != prev_band:
            cliff_events.append({"month": m, "seats": billed_seats, "from_band": prev_band, "to_band": band_name})
        prev_band = band_name

        timeline.append(
            {
                "month": m,
                "seats": billed_seats,
                "tier_band": band_name,
                "effective_seat_price_usd": round(eff_unit_p, 2),
                "monthly_cost_usd": round(monthly_cost, 2),
                "cumulative_spend_usd": round(cumulative, 2),
            }
        )

    return {
        "plugin_id": PLUGIN_ID,
        "months": n_months,
        "starting_seats": int(initial_seats),
        "ending_seats": timeline[-1]["seats"],
        "peak_monthly_spend_usd": round(max(r["monthly_cost_usd"] for r in timeline), 2),
        "total_horizon_spend_usd": round(cumulative, 2),
        "cliff_events": cliff_events,
        "timeline": timeline,
    }


def compare_prepay_vs_monthly(
    initial_seats: int,
    monthly_seat_price_usd: float,
    monthly_hires: float = 2.0,
    annual_discount_pct: float = 15.0,
    committed_seats: int | None = None,
    monthly_attrition_rate: float = 0.01,
) -> dict[str, Any]:
    """Compare pay-as-you-go monthly billing against annual prepay commitment."""
    init_s = int(_num(initial_seats, "initial_seats", minimum=1))
    price = _num(monthly_seat_price_usd, "monthly_seat_price_usd", minimum=0.0)
    hires = _num(monthly_hires, "monthly_hires", minimum=0.0)
    disc = _num(annual_discount_pct, "annual_discount_pct", minimum=0.0, maximum=60.0) / 100.0
    attrition = _num(monthly_attrition_rate, "monthly_attrition_rate", minimum=0.0, maximum=0.5)

    proj = forecast_seat_spend(
        initial_seats=init_s,
        months=12,
        monthly_hires=hires,
        monthly_attrition_rate=attrition,
        seat_price_usd=price,
    )
    monthly_total = proj["total_horizon_spend_usd"]
    avg_seats = sum(r["seats"] for r in proj["timeline"]) / 12.0
    commit = int(_num(committed_seats, "committed_seats", minimum=1)) if committed_seats is not None else max(init_s, int(round(avg_seats)))

    discounted_price = price * (1.0 - disc)
    prepay_base = commit * discounted_price * 12.0
    trueup_cost = sum(max(0, r["seats"] - commit) * price for r in proj["timeline"])
    unused_seat_months = sum(max(0, commit - r["seats"]) for r in proj["timeline"])
    annual_total = prepay_base + trueup_cost
    savings = monthly_total - annual_total
    pct = (savings / monthly_total * 100.0) if monthly_total > 0 else 0.0

    return {
        "plugin_id": PLUGIN_ID,
        "committed_seats": commit,
        "ending_projected_seats": proj["ending_seats"],
        "monthly_billing_annual_usd": round(monthly_total, 2),
        "annual_prepay_base_usd": round(prepay_base, 2),
        "estimated_trueup_usd": round(trueup_cost, 2),
        "annual_prepay_total_usd": round(annual_total, 2),
        "unused_seat_months": unused_seat_months,
        "net_savings_usd": round(savings, 2),
        "savings_pct": round(pct, 2),
        "recommended": "annual_prepay" if savings > 0 else "monthly_flex",
    }


def detect_tier_cliffs(
    current_seats: int,
    projected_seats: int,
    tier_bands: list[dict[str, Any]],
) -> dict[str, Any]:
    """List tier threshold crossings between current_seats and projected_seats."""
    cur = int(_num(current_seats, "current_seats", minimum=0))
    proj = int(_num(projected_seats, "projected_seats", minimum=0))
    if not isinstance(tier_bands, list) or not tier_bands:
        raise ValueError("'tier_bands' must be a non-empty list.")

    sorted_bands = sorted(tier_bands, key=lambda b: int(b.get("min_seats", 0)))
    crossings: list[dict[str, Any]] = []
    for idx in range(1, len(sorted_bands)):
        prev_b = sorted_bands[idx - 1]
        next_b = sorted_bands[idx]
        threshold = int(next_b.get("min_seats", 0))
        if cur < threshold <= proj:
            bill_before = (threshold - 1) * float(prev_b.get("seat_price_usd", 0.0)) + float(prev_b.get("platform_fee_usd", 0.0))
            bill_at = threshold * float(next_b.get("seat_price_usd", 0.0)) + float(next_b.get("platform_fee_usd", 0.0))
            crossings.append(
                {
                    "threshold_seats": threshold,
                    "from_band": str(prev_b.get("name", f"band_{prev_b.get('min_seats', 0)}")),
                    "to_band": str(next_b.get("name", f"band_{threshold}")),
                    "bill_at_prev_seat_usd": round(bill_before, 2),
                    "bill_at_threshold_usd": round(bill_at, 2),
                    "step_delta_usd": round(bill_at - bill_before, 2),
                    "seats_away": threshold - cur,
                }
            )

    return {
        "plugin_id": PLUGIN_ID,
        "current_seats": cur,
        "projected_seats": proj,
        "cliffs_crossed_count": len(crossings),
        "cliffs": crossings,
    }


def build_variance_bands(
    initial_seats: int,
    base_monthly_hires: float,
    seat_price_usd: float,
    months: int = 12,
    hires_variance_ratio: float = 0.35,
    base_attrition_rate: float = 0.015,
    tier_bands: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Generate low, base, and high spend forecast bands."""
    var = _num(hires_variance_ratio, "hires_variance_ratio", minimum=0.0, maximum=0.8)
    attr = _num(base_attrition_rate, "base_attrition_rate", minimum=0.0, maximum=0.4)
    low = forecast_seat_spend(
        initial_seats=initial_seats,
        months=months,
        monthly_hires=base_monthly_hires * (1.0 - var),
        monthly_attrition_rate=min(0.45, attr * 1.4),
        seat_price_usd=seat_price_usd,
        tier_bands=tier_bands,
    )
    base = forecast_seat_spend(
        initial_seats=initial_seats,
        months=months,
        monthly_hires=base_monthly_hires,
        monthly_attrition_rate=attr,
        seat_price_usd=seat_price_usd,
        tier_bands=tier_bands,
    )
    high = forecast_seat_spend(
        initial_seats=initial_seats,
        months=months,
        monthly_hires=base_monthly_hires * (1.0 + var),
        monthly_attrition_rate=max(0.0, attr * 0.5),
        seat_price_usd=seat_price_usd,
        tier_bands=tier_bands,
    )
    return {
        "plugin_id": PLUGIN_ID,
        "months": int(months),
        "low_total_spend_usd": low["total_horizon_spend_usd"],
        "base_total_spend_usd": base["total_horizon_spend_usd"],
        "high_total_spend_usd": high["total_horizon_spend_usd"],
        "spread_usd": round(high["total_horizon_spend_usd"] - low["total_horizon_spend_usd"], 2),
        "ending_seats_band": {
            "low": low["ending_seats"],
            "base": base["ending_seats"],
            "high": high["ending_seats"],
        },
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "forecast_seat_spend":
        return forecast_seat_spend(
            initial_seats=int(args.get("initial_seats", 0)),
            months=int(args.get("months", 12)),
            monthly_hires=float(args.get("monthly_hires", 0.0)),
            monthly_growth_rate=float(args.get("monthly_growth_rate", 0.0)),
            monthly_attrition_rate=float(args.get("monthly_attrition_rate", 0.01)),
            seat_price_usd=float(args.get("seat_price_usd", 30.0)),
            tier_bands=args.get("tier_bands"),
            annual_discount_pct=float(args.get("annual_discount_pct", 0.0)),
        )
    if name == "compare_prepay_vs_monthly":
        return compare_prepay_vs_monthly(
            initial_seats=int(args.get("initial_seats", 1)),
            monthly_seat_price_usd=float(args.get("monthly_seat_price_usd", 0.0)),
            monthly_hires=float(args.get("monthly_hires", 2.0)),
            annual_discount_pct=float(args.get("annual_discount_pct", 15.0)),
            committed_seats=args.get("committed_seats"),
            monthly_attrition_rate=float(args.get("monthly_attrition_rate", 0.01)),
        )
    if name == "detect_tier_cliffs":
        return detect_tier_cliffs(
            current_seats=int(args.get("current_seats", 0)),
            projected_seats=int(args.get("projected_seats", 0)),
            tier_bands=args.get("tier_bands", []),
        )
    if name == "build_variance_bands":
        return build_variance_bands(
            initial_seats=int(args.get("initial_seats", 0)),
            base_monthly_hires=float(args.get("base_monthly_hires", 0.0)),
            seat_price_usd=float(args.get("seat_price_usd", 0.0)),
            months=int(args.get("months", 12)),
            hires_variance_ratio=float(args.get("hires_variance_ratio", 0.35)),
            base_attrition_rate=float(args.get("base_attrition_rate", 0.015)),
            tier_bands=args.get("tier_bands"),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="Headcount Growth & SaaS Spend Forecaster CLI")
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
