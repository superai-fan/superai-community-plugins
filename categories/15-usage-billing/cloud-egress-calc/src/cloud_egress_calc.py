"""Cloud Storage & Egress Cost Modeler (superai-cloud-egress-calc).

Pure Python 3.12 stdlib MCP plugin modeling object storage tiers, lifecycle
cold transitions, replication overhead, progressive egress fee curves, and
multi-month growth forecasts.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-cloud-egress-calc"

DEFAULT_STORAGE_TIERS: dict[str, dict[str, float]] = {
    "standard": {
        "gb_month_usd": 0.023,
        "put_per_1k_usd": 0.005,
        "get_per_1k_usd": 0.0004,
        "retrieval_per_gb_usd": 0.0,
        "transition_per_1k_usd": 0.0,
        "min_days": 0.0,
    },
    "infrequent": {
        "gb_month_usd": 0.0125,
        "put_per_1k_usd": 0.01,
        "get_per_1k_usd": 0.001,
        "retrieval_per_gb_usd": 0.01,
        "transition_per_1k_usd": 0.01,
        "min_days": 30.0,
    },
    "archive": {
        "gb_month_usd": 0.004,
        "put_per_1k_usd": 0.03,
        "get_per_1k_usd": 0.004,
        "retrieval_per_gb_usd": 0.02,
        "transition_per_1k_usd": 0.03,
        "min_days": 90.0,
    },
    "deep_archive": {
        "gb_month_usd": 0.00099,
        "put_per_1k_usd": 0.05,
        "get_per_1k_usd": 0.005,
        "retrieval_per_gb_usd": 0.03,
        "transition_per_1k_usd": 0.05,
        "min_days": 180.0,
    },
}

DEFAULT_EGRESS_BRACKETS: list[dict[str, float | None]] = [
    {"limit_gb": 100.0, "price_per_gb": 0.0},
    {"limit_gb": 10_240.0, "price_per_gb": 0.09},
    {"limit_gb": 51_200.0, "price_per_gb": 0.085},
    {"limit_gb": 153_600.0, "price_per_gb": 0.07},
    {"limit_gb": None, "price_per_gb": 0.05},
]

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "estimate_storage_bill",
        "description": (
            "Estimate monthly object storage, request, retrieval, and cross-region "
            "replication charges across storage tiers."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "tier_allocations": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "tier": {"type": "string"},
                            "gb_stored": {"type": "number", "minimum": 0},
                            "put_requests": {"type": "number", "minimum": 0},
                            "get_requests": {"type": "number", "minimum": 0},
                            "retrieved_gb": {"type": "number", "minimum": 0},
                        },
                        "required": ["tier", "gb_stored"],
                    },
                },
                "replication_regions": {"type": "integer", "minimum": 0, "default": 0},
                "replication_per_gb_usd": {"type": "number", "minimum": 0, "default": 0.02},
                "monthly_new_gb": {"type": "number", "minimum": 0, "default": 0.0},
            },
            "required": ["tier_allocations"],
        },
    },
    {
        "name": "calculate_tiered_egress",
        "description": (
            "Compute progressive internet egress costs across pricing brackets, "
            "with optional CDN cache offload comparison."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "monthly_egress_gb": {"type": "number", "minimum": 0},
                "cdn_offload_ratio": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.0},
                "cdn_per_gb_usd": {"type": "number", "minimum": 0, "default": 0.025},
                "origin_to_cdn_per_gb_usd": {"type": "number", "minimum": 0, "default": 0.0},
                "brackets": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["monthly_egress_gb"],
        },
    },
    {
        "name": "optimize_lifecycle_policy",
        "description": (
            "Compare keeping data in standard storage versus lifecycle transitions "
            "to infrequent and archive tiers."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "total_gb": {"type": "number", "minimum": 0},
                "avg_object_mb": {"type": "number", "exclusiveMinimum": 0, "default": 4.0},
                "standard_share": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.25},
                "infrequent_share": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.35},
                "archive_share": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.40},
                "monthly_retrieval_ratio_ia": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.08},
                "monthly_retrieval_ratio_archive": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.02},
                "monthly_churn_objects_ratio": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.05},
            },
            "required": ["total_gb"],
        },
    },
    {
        "name": "forecast_growth_curve",
        "description": (
            "Project month-by-month storage accumulation, egress fees, and cumulative "
            "TCO under monthly compound growth."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "months": {"type": "integer", "minimum": 1, "maximum": 60, "default": 12},
                "initial_storage_gb": {"type": "number", "minimum": 0},
                "monthly_added_gb": {"type": "number", "minimum": 0},
                "monthly_growth_rate": {"type": "number", "minimum": 0, "maximum": 2.0, "default": 0.1},
                "initial_egress_gb": {"type": "number", "minimum": 0},
                "cold_tier_share_after_ramp": {"type": "number", "minimum": 0, "maximum": 0.95, "default": 0.5},
                "cdn_offload_ratio": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.0},
            },
            "required": ["initial_storage_gb", "monthly_added_gb", "initial_egress_gb"],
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


def estimate_storage_bill(
    tier_allocations: list[dict[str, Any]],
    replication_regions: int = 0,
    replication_per_gb_usd: float = 0.02,
    monthly_new_gb: float = 0.0,
) -> dict[str, Any]:
    """Estimate monthly storage, request, retrieval, and replication costs."""
    if not isinstance(tier_allocations, list) or not tier_allocations:
        raise ValueError("'tier_allocations' must be a non-empty list.")
    rep_regions = int(_num(replication_regions, "replication_regions", minimum=0))
    rep_price = _num(replication_per_gb_usd, "replication_per_gb_usd", minimum=0.0)
    new_gb = _num(monthly_new_gb, "monthly_new_gb", minimum=0.0)

    breakdown: list[dict[str, Any]] = []
    storage_total = 0.0
    request_total = 0.0
    retrieval_total = 0.0
    total_gb = 0.0

    for idx, entry in enumerate(tier_allocations):
        if not isinstance(entry, dict) or "tier" not in entry or "gb_stored" not in entry:
            raise ValueError(f"tier_allocations[{idx}] must include 'tier' and 'gb_stored'.")
        tier_name = str(entry["tier"]).lower().strip()
        if tier_name not in DEFAULT_STORAGE_TIERS:
            raise ValueError(f"Unsupported storage tier: {tier_name!r}.")
        rate = DEFAULT_STORAGE_TIERS[tier_name]
        gb = _num(entry["gb_stored"], f"tier[{idx}].gb_stored", minimum=0.0)
        puts = _num(entry.get("put_requests", 0.0), f"tier[{idx}].put_requests", minimum=0.0)
        gets = _num(entry.get("get_requests", 0.0), f"tier[{idx}].get_requests", minimum=0.0)
        ret_gb = _num(entry.get("retrieved_gb", 0.0), f"tier[{idx}].retrieved_gb", minimum=0.0)

        # Cross-region replication multiplies stored capacity.
        billed_gb = gb * (1 + rep_regions)
        s_cost = billed_gb * rate["gb_month_usd"]
        req_cost = (puts / 1000.0) * rate["put_per_1k_usd"] + (gets / 1000.0) * rate["get_per_1k_usd"]
        ret_cost = ret_gb * rate["retrieval_per_gb_usd"]

        total_gb += gb
        storage_total += s_cost
        request_total += req_cost
        retrieval_total += ret_cost
        breakdown.append(
            {
                "tier": tier_name,
                "primary_gb": round(gb, 2),
                "replicated_total_gb": round(billed_gb, 2),
                "storage_cost_usd": round(s_cost, 4),
                "request_cost_usd": round(req_cost, 4),
                "retrieval_cost_usd": round(ret_cost, 4),
                "tier_total_usd": round(s_cost + req_cost + ret_cost, 4),
            }
        )

    replication_transfer_cost = new_gb * rep_regions * rep_price
    grand_total = storage_total + request_total + retrieval_total + replication_transfer_cost
    return {
        "plugin_id": PLUGIN_ID,
        "total_primary_gb": round(total_gb, 2),
        "replication_regions": rep_regions,
        "storage_cost_usd": round(storage_total, 4),
        "request_cost_usd": round(request_total, 4),
        "retrieval_cost_usd": round(retrieval_total, 4),
        "replication_transfer_cost_usd": round(replication_transfer_cost, 4),
        "monthly_total_usd": round(grand_total, 4),
        "effective_cost_per_gb_usd": round(grand_total / total_gb, 5) if total_gb > 0 else 0.0,
        "tiers": breakdown,
    }


def _apply_brackets(volume_gb: float, brackets: list[dict[str, float | None]]) -> tuple[float, list[dict[str, Any]]]:
    remaining = volume_gb
    prev_limit = 0.0
    total = 0.0
    detail: list[dict[str, Any]] = []

    for bracket in brackets:
        if remaining <= 0.0:
            break
        limit = bracket.get("limit_gb")
        price = _num(bracket["price_per_gb"], "price_per_gb", minimum=0.0)
        span = remaining if limit is None else max(0.0, float(limit) - prev_limit)
        used = min(remaining, span)
        cost = used * price
        total += cost
        detail.append(
            {
                "gb_in_bracket": round(used, 2),
                "price_per_gb_usd": price,
                "cost_usd": round(cost, 4),
            }
        )
        remaining -= used
        if limit is not None:
            prev_limit = float(limit)
    return total, detail


def calculate_tiered_egress(
    monthly_egress_gb: float,
    cdn_offload_ratio: float = 0.0,
    cdn_per_gb_usd: float = 0.025,
    origin_to_cdn_per_gb_usd: float = 0.0,
    brackets: list[dict[str, float | None]] | None = None,
) -> dict[str, Any]:
    """Calculate progressive egress costs with optional CDN cache offload savings."""
    egress_gb = _num(monthly_egress_gb, "monthly_egress_gb", minimum=0.0)
    offload = _num(cdn_offload_ratio, "cdn_offload_ratio", minimum=0.0, maximum=1.0)
    cdn_rate = _num(cdn_per_gb_usd, "cdn_per_gb_usd", minimum=0.0)
    origin_cdn_rate = _num(origin_to_cdn_per_gb_usd, "origin_to_cdn_per_gb_usd", minimum=0.0)
    schedule = brackets if brackets else DEFAULT_EGRESS_BRACKETS

    direct_cost, direct_detail = _apply_brackets(egress_gb, schedule)
    origin_gb = egress_gb * (1.0 - offload)
    cdn_gb = egress_gb * offload
    origin_cost, _ = _apply_brackets(origin_gb, schedule)
    cdn_cost = cdn_gb * (cdn_rate + origin_cdn_rate)
    optimized_cost = origin_cost + cdn_cost
    savings = direct_cost - optimized_cost
    savings_pct = (savings / direct_cost * 100.0) if direct_cost > 0 else 0.0

    return {
        "plugin_id": PLUGIN_ID,
        "monthly_egress_gb": round(egress_gb, 2),
        "origin_direct_cost_usd": round(direct_cost, 4),
        "origin_direct_effective_per_gb": round(direct_cost / egress_gb, 5) if egress_gb > 0 else 0.0,
        "cdn_offload_ratio": offload,
        "optimized_total_cost_usd": round(optimized_cost, 4),
        "origin_component_usd": round(origin_cost, 4),
        "cdn_component_usd": round(cdn_cost, 4),
        "monthly_savings_usd": round(savings, 4),
        "savings_pct": round(savings_pct, 2),
        "direct_brackets": direct_detail,
    }


def optimize_lifecycle_policy(
    total_gb: float,
    avg_object_mb: float = 4.0,
    standard_share: float = 0.25,
    infrequent_share: float = 0.35,
    archive_share: float = 0.40,
    monthly_retrieval_ratio_ia: float = 0.08,
    monthly_retrieval_ratio_archive: float = 0.02,
    monthly_churn_objects_ratio: float = 0.05,
) -> dict[str, Any]:
    """Compare hot-only storage against a tiered lifecycle transition policy."""
    capacity = _num(total_gb, "total_gb", minimum=0.0)
    obj_mb = _num(avg_object_mb, "avg_object_mb", minimum=0.001)
    s_std = _num(standard_share, "standard_share", minimum=0.0, maximum=1.0)
    s_ia = _num(infrequent_share, "infrequent_share", minimum=0.0, maximum=1.0)
    s_arc = _num(archive_share, "archive_share", minimum=0.0, maximum=1.0)
    if abs((s_std + s_ia + s_arc) - 1.0) > 1e-3:
        raise ValueError("Storage shares ('standard_share', 'infrequent_share', 'archive_share') must sum to 1.0.")
    ret_ia = _num(monthly_retrieval_ratio_ia, "monthly_retrieval_ratio_ia", minimum=0.0, maximum=1.0)
    ret_arc = _num(monthly_retrieval_ratio_archive, "monthly_retrieval_ratio_archive", minimum=0.0, maximum=1.0)
    churn = _num(monthly_churn_objects_ratio, "monthly_churn_objects_ratio", minimum=0.0, maximum=1.0)

    baseline_monthly = capacity * DEFAULT_STORAGE_TIERS["standard"]["gb_month_usd"]
    ia_gb = capacity * s_ia
    arc_gb = capacity * s_arc
    std_gb = capacity * s_std

    objects_per_gb = 1024.0 / obj_mb
    transition_cost = (
        (ia_gb * churn * objects_per_gb / 1000.0) * DEFAULT_STORAGE_TIERS["infrequent"]["transition_per_1k_usd"]
        + (arc_gb * churn * objects_per_gb / 1000.0) * DEFAULT_STORAGE_TIERS["archive"]["transition_per_1k_usd"]
    )
    lifecycle_storage = (
        std_gb * DEFAULT_STORAGE_TIERS["standard"]["gb_month_usd"]
        + ia_gb * DEFAULT_STORAGE_TIERS["infrequent"]["gb_month_usd"]
        + arc_gb * DEFAULT_STORAGE_TIERS["archive"]["gb_month_usd"]
    )
    retrieval_cost = (
        ia_gb * ret_ia * DEFAULT_STORAGE_TIERS["infrequent"]["retrieval_per_gb_usd"]
        + arc_gb * ret_arc * DEFAULT_STORAGE_TIERS["archive"]["retrieval_per_gb_usd"]
    )
    lifecycle_total = lifecycle_storage + transition_cost + retrieval_cost
    savings = baseline_monthly - lifecycle_total
    pct = (savings / baseline_monthly * 100.0) if baseline_monthly > 0 else 0.0

    return {
        "plugin_id": PLUGIN_ID,
        "total_gb": round(capacity, 2),
        "baseline_all_standard_usd": round(baseline_monthly, 4),
        "lifecycle_storage_usd": round(lifecycle_storage, 4),
        "lifecycle_transition_usd": round(transition_cost, 4),
        "lifecycle_retrieval_usd": round(retrieval_cost, 4),
        "lifecycle_total_usd": round(lifecycle_total, 4),
        "monthly_savings_usd": round(savings, 4),
        "annual_savings_usd": round(savings * 12.0, 2),
        "savings_pct": round(pct, 2),
        "recommended": "lifecycle_tiered" if savings > 0 else "keep_standard",
    }


def forecast_growth_curve(
    initial_storage_gb: float,
    monthly_added_gb: float,
    initial_egress_gb: float,
    months: int = 12,
    monthly_growth_rate: float = 0.1,
    cold_tier_share_after_ramp: float = 0.5,
    cdn_offload_ratio: float = 0.0,
) -> dict[str, Any]:
    """Forecast monthly storage, egress spend, and cumulative TCO."""
    storage = _num(initial_storage_gb, "initial_storage_gb", minimum=0.0)
    added = _num(monthly_added_gb, "monthly_added_gb", minimum=0.0)
    egress = _num(initial_egress_gb, "initial_egress_gb", minimum=0.0)
    rate = _num(monthly_growth_rate, "monthly_growth_rate", minimum=0.0, maximum=2.0)
    cold_target = _num(cold_tier_share_after_ramp, "cold_tier_share_after_ramp", minimum=0.0, maximum=0.95)
    offload = _num(cdn_offload_ratio, "cdn_offload_ratio", minimum=0.0, maximum=1.0)
    if months < 1 or months > 60:
        raise ValueError("'months' must be between 1 and 60.")

    timeline: list[dict[str, Any]] = []
    cumulative = 0.0

    for month in range(1, int(months) + 1):
        if month > 1:
            added *= 1.0 + rate
            egress *= 1.0 + rate
        storage += added
        cold_share = min(cold_target, (month / 6.0) * cold_target)
        hot_gb = storage * (1.0 - cold_share)
        cold_gb = storage * cold_share
        s_cost = (
            hot_gb * DEFAULT_STORAGE_TIERS["standard"]["gb_month_usd"]
            + cold_gb * DEFAULT_STORAGE_TIERS["infrequent"]["gb_month_usd"]
        )
        eg_res = calculate_tiered_egress(egress, cdn_offload_ratio=offload)
        e_cost = eg_res["optimized_total_cost_usd"]
        total_m = s_cost + e_cost
        cumulative += total_m
        timeline.append(
            {
                "month": month,
                "storage_gb": round(storage, 2),
                "egress_gb": round(egress, 2),
                "cold_share_pct": round(cold_share * 100.0, 1),
                "storage_cost_usd": round(s_cost, 2),
                "egress_cost_usd": round(e_cost, 2),
                "monthly_total_usd": round(total_m, 2),
                "cumulative_tco_usd": round(cumulative, 2),
            }
        )

    return {
        "plugin_id": PLUGIN_ID,
        "months": int(months),
        "ending_storage_gb": timeline[-1]["storage_gb"],
        "ending_egress_gb": timeline[-1]["egress_gb"],
        "cumulative_tco_usd": timeline[-1]["cumulative_tco_usd"],
        "timeline": timeline,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "estimate_storage_bill":
        return estimate_storage_bill(
            tier_allocations=args.get("tier_allocations", []),
            replication_regions=int(args.get("replication_regions", 0)),
            replication_per_gb_usd=float(args.get("replication_per_gb_usd", 0.02)),
            monthly_new_gb=float(args.get("monthly_new_gb", 0.0)),
        )
    if name == "calculate_tiered_egress":
        return calculate_tiered_egress(
            monthly_egress_gb=args.get("monthly_egress_gb", 0),
            cdn_offload_ratio=float(args.get("cdn_offload_ratio", 0.0)),
            cdn_per_gb_usd=float(args.get("cdn_per_gb_usd", 0.025)),
            origin_to_cdn_per_gb_usd=float(args.get("origin_to_cdn_per_gb_usd", 0.0)),
            brackets=args.get("brackets"),
        )
    if name == "optimize_lifecycle_policy":
        return optimize_lifecycle_policy(
            total_gb=args.get("total_gb", 0),
            avg_object_mb=float(args.get("avg_object_mb", 4.0)),
            standard_share=float(args.get("standard_share", 0.25)),
            infrequent_share=float(args.get("infrequent_share", 0.35)),
            archive_share=float(args.get("archive_share", 0.40)),
            monthly_retrieval_ratio_ia=float(args.get("monthly_retrieval_ratio_ia", 0.08)),
            monthly_retrieval_ratio_archive=float(args.get("monthly_retrieval_ratio_archive", 0.02)),
            monthly_churn_objects_ratio=float(args.get("monthly_churn_objects_ratio", 0.05)),
        )
    if name == "forecast_growth_curve":
        return forecast_growth_curve(
            initial_storage_gb=args.get("initial_storage_gb", 0),
            monthly_added_gb=args.get("monthly_added_gb", 0),
            initial_egress_gb=args.get("initial_egress_gb", 0),
            months=int(args.get("months", 12)),
            monthly_growth_rate=float(args.get("monthly_growth_rate", 0.1)),
            cold_tier_share_after_ramp=float(args.get("cold_tier_share_after_ramp", 0.5)),
            cdn_offload_ratio=float(args.get("cdn_offload_ratio", 0.0)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="Cloud Storage & Egress Cost Modeler CLI")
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
