"""SaaS Seat Utilization & Renewal Auditor (superai-saas-seat-auditor).

Pure Python 3.12 stdlib MCP plugin detecting dormant seats, recommending license
tier downgrades, spotting overlapping SaaS tools, and modeling annual renewal
savings.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-saas-seat-auditor"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_seat_utilization",
        "description": (
            "Classify SaaS seats as active, light, dormant, or never_used and "
            "quantify reclaimable monthly and annual license waste."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "seats": {"type": "array", "items": {"type": "object"}},
                "dormant_days_threshold": {"type": "integer", "minimum": 1, "default": 45},
                "light_days_threshold": {"type": "integer", "minimum": 1, "default": 14},
                "min_active_days_30d": {"type": "integer", "minimum": 0, "default": 5},
            },
            "required": ["seats"],
        },
    },
    {
        "name": "recommend_tier_downgrades",
        "description": (
            "Recommend safe license tier downgrades by matching each user's used "
            "features against an ordered tier catalog."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "seats": {"type": "array", "items": {"type": "object"}},
                "tier_catalog": {
                    "type": "array",
                    "description": "Ordered tiers per app or globally with name, monthly_cost_usd, features.",
                    "items": {"type": "object"},
                },
            },
            "required": ["seats", "tier_catalog"],
        },
    },
    {
        "name": "detect_overlapping_tools",
        "description": (
            "Detect overlapping SaaS subscriptions sharing capability categories "
            "and estimate consolidation savings."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "subscriptions": {"type": "array", "items": {"type": "object"}},
                "min_overlap_ratio": {"type": "number", "minimum": 0.1, "maximum": 1.0, "default": 0.5},
                "migration_cost_factor": {"type": "number", "minimum": 0, "default": 0.15},
            },
            "required": ["subscriptions"],
        },
    },
    {
        "name": "model_renewal_savings",
        "description": (
            "Combine dormant-seat reclamation, tier downgrades, tool consolidation, "
            "and renewal discount assumptions into an annual savings forecast."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "seats": {"type": "array", "items": {"type": "object"}},
                "tier_catalog": {"type": "array", "items": {"type": "object"}},
                "subscriptions": {"type": "array", "items": {"type": "object"}},
                "dormant_days_threshold": {"type": "integer", "minimum": 1, "default": 45},
                "target_negotiation_discount_pct": {"type": "number", "minimum": 0, "maximum": 60, "default": 10.0},
            },
            "required": ["seats"],
        },
    },
]


def _num(val: Any, name: str, minimum: float | None = None) -> float:
    try:
        out = float(val)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Field '{name}' must be numeric.") from exc
    if math.isnan(out) or math.isinf(out):
        raise ValueError(f"Field '{name}' must be finite.")
    if minimum is not None and out < minimum:
        raise ValueError(f"Field '{name}' must be >= {minimum}.")
    return out


def audit_seat_utilization(
    seats: list[dict[str, Any]],
    dormant_days_threshold: int = 45,
    light_days_threshold: int = 14,
    min_active_days_30d: int = 5,
) -> dict[str, Any]:
    """Audit seat activity and identify reclaimable dormant/unused licenses."""
    if not isinstance(seats, list) or not seats:
        raise ValueError("'seats' must be a non-empty list.")
    if dormant_days_threshold < light_days_threshold:
        raise ValueError("'dormant_days_threshold' must be >= 'light_days_threshold'.")

    counts = {"active": 0, "light": 0, "dormant": 0, "never_used": 0}
    total_monthly_cost = 0.0
    reclaimable_monthly_cost = 0.0
    reclaim_candidates: list[dict[str, Any]] = []
    by_app: dict[str, dict[str, Any]] = {}

    for idx, seat in enumerate(seats):
        if not isinstance(seat, dict):
            raise ValueError(f"seats[{idx}] must be an object.")
        user = str(seat.get("user", f"user_{idx}"))
        app = str(seat.get("app", "default"))
        tier = str(seat.get("tier", "standard"))
        monthly_cost = _num(seat.get("monthly_cost_usd", 0.0), f"seats[{idx}].monthly_cost_usd", minimum=0.0)
        days_since = seat.get("days_since_login")
        active_days = int(_num(seat.get("active_days_30d", 0), f"seats[{idx}].active_days_30d", minimum=0.0))
        exempt = bool(seat.get("exempt", False))

        if days_since is None or float(days_since) < 0:
            status = "never_used"
        else:
            dsl = float(days_since)
            if dsl >= dormant_days_threshold:
                status = "dormant"
            elif dsl >= light_days_threshold or active_days < min_active_days_30d:
                status = "light"
            else:
                status = "active"

        counts[status] += 1
        total_monthly_cost += monthly_cost

        app_bucket = by_app.setdefault(
            app,
            {"seats": 0, "active": 0, "light": 0, "dormant": 0, "never_used": 0, "monthly_cost_usd": 0.0, "waste_usd": 0.0},
        )
        app_bucket["seats"] += 1
        app_bucket[status] += 1
        app_bucket["monthly_cost_usd"] += monthly_cost

        if status in {"dormant", "never_used"} and not exempt:
            reclaimable_monthly_cost += monthly_cost
            app_bucket["waste_usd"] += monthly_cost
            reclaim_candidates.append(
                {
                    "user": user,
                    "app": app,
                    "tier": tier,
                    "status": status,
                    "days_since_login": days_since,
                    "monthly_cost_usd": round(monthly_cost, 2),
                    "annual_cost_usd": round(monthly_cost * 12.0, 2),
                    "action": "reclaim_license",
                }
            )

    total_seats = len(seats)
    utilization_rate = (counts["active"] + 0.5 * counts["light"]) / total_seats
    app_summary = {
        app: {
            **stats,
            "monthly_cost_usd": round(stats["monthly_cost_usd"], 2),
            "waste_usd": round(stats["waste_usd"], 2),
            "utilization_pct": round(((stats["active"] + 0.5 * stats["light"]) / stats["seats"]) * 100.0, 1),
        }
        for app, stats in sorted(by_app.items())
    }

    return {
        "plugin_id": PLUGIN_ID,
        "total_seats": total_seats,
        "status_counts": counts,
        "weighted_utilization_pct": round(utilization_rate * 100.0, 2),
        "total_monthly_cost_usd": round(total_monthly_cost, 2),
        "reclaimable_monthly_cost_usd": round(reclaimable_monthly_cost, 2),
        "reclaimable_annual_cost_usd": round(reclaimable_monthly_cost * 12.0, 2),
        "reclaim_candidates": sorted(reclaim_candidates, key=lambda x: x["monthly_cost_usd"], reverse=True),
        "by_app": app_summary,
    }


def recommend_tier_downgrades(
    seats: list[dict[str, Any]],
    tier_catalog: list[dict[str, Any]],
) -> dict[str, Any]:
    """Recommend lower-cost tiers whose feature set covers each user's actual usage."""
    if not isinstance(seats, list) or not seats:
        raise ValueError("'seats' must be a non-empty list.")
    if not isinstance(tier_catalog, list) or not tier_catalog:
        raise ValueError("'tier_catalog' must be a non-empty list.")

    normalized_tiers: list[dict[str, Any]] = []
    for idx, tier in enumerate(tier_catalog):
        if not isinstance(tier, dict) or "name" not in tier:
            raise ValueError(f"tier_catalog[{idx}] must include 'name'.")
        normalized_tiers.append(
            {
                "app": str(tier.get("app", "*")),
                "name": str(tier["name"]),
                "monthly_cost_usd": _num(tier.get("monthly_cost_usd", 0.0), f"tier[{idx}].monthly_cost_usd", minimum=0.0),
                "features": {str(f).lower() for f in tier.get("features", [])},
            }
        )

    recommendations: list[dict[str, Any]] = []
    monthly_savings = 0.0

    for idx, seat in enumerate(seats):
        user = str(seat.get("user", f"user_{idx}"))
        app = str(seat.get("app", "*"))
        current_tier = str(seat.get("tier", "unknown"))
        current_cost = _num(seat.get("monthly_cost_usd", 0.0), f"seats[{idx}].monthly_cost_usd", minimum=0.0)
        used_features = {str(f).lower() for f in seat.get("features_used", [])}

        eligible = [
            t
            for t in normalized_tiers
            if (t["app"] == app or t["app"] == "*")
            and used_features.issubset(t["features"])
            and t["monthly_cost_usd"] < current_cost - 0.01
        ]
        if eligible:
            eligible.sort(key=lambda t: (t["monthly_cost_usd"], len(t["features"])))
            best = eligible[0]
            delta = current_cost - best["monthly_cost_usd"]
            monthly_savings += delta
            recommendations.append(
                {
                    "user": user,
                    "app": app,
                    "current_tier": current_tier,
                    "recommended_tier": best["name"],
                    "current_monthly_usd": round(current_cost, 2),
                    "recommended_monthly_usd": round(best["monthly_cost_usd"], 2),
                    "monthly_savings_usd": round(delta, 2),
                    "annual_savings_usd": round(delta * 12.0, 2),
                    "features_used": sorted(used_features),
                }
            )

    return {
        "plugin_id": PLUGIN_ID,
        "downgrade_count": len(recommendations),
        "monthly_savings_usd": round(monthly_savings, 2),
        "annual_savings_usd": round(monthly_savings * 12.0, 2),
        "recommendations": sorted(recommendations, key=lambda x: x["monthly_savings_usd"], reverse=True),
    }


def detect_overlapping_tools(
    subscriptions: list[dict[str, Any]],
    min_overlap_ratio: float = 0.5,
    migration_cost_factor: float = 0.15,
) -> dict[str, Any]:
    """Identify overlapping subscriptions by capability sets and estimate savings."""
    if not isinstance(subscriptions, list) or len(subscriptions) < 2:
        raise ValueError("'subscriptions' must contain at least 2 entries.")
    if not (0.1 <= min_overlap_ratio <= 1.0):
        raise ValueError("'min_overlap_ratio' must be in [0.1, 1.0].")
    mig_factor = _num(migration_cost_factor, "migration_cost_factor", minimum=0.0)

    normalized: list[dict[str, Any]] = []
    for idx, sub in enumerate(subscriptions):
        name = str(sub.get("name", f"tool_{idx}"))
        caps = {str(c).lower().strip() for c in sub.get("capabilities", []) if str(c).strip()}
        annual = _num(sub.get("annual_cost_usd", 0.0), f"sub[{idx}].annual_cost_usd", minimum=0.0)
        seats = int(_num(sub.get("seats", 1), f"sub[{idx}].seats", minimum=0.0))
        satisfaction = _num(sub.get("satisfaction_score", 3.5), f"sub[{idx}].satisfaction_score", minimum=0.0)
        normalized.append(
            {
                "name": name,
                "capabilities": caps,
                "annual_cost_usd": annual,
                "seats": seats,
                "satisfaction_score": satisfaction,
            }
        )

    overlaps: list[dict[str, Any]] = []
    for i in range(len(normalized)):
        for j in range(i + 1, len(normalized)):
            left = normalized[i]
            right = normalized[j]
            if not left["capabilities"] or not right["capabilities"]:
                continue
            shared = left["capabilities"] & right["capabilities"]
            union = left["capabilities"] | right["capabilities"]
            overlap_ratio = len(shared) / min(len(left["capabilities"]), len(right["capabilities"]))
            jaccard = len(shared) / len(union)
            if overlap_ratio >= min_overlap_ratio:
                # Prefer keeping tool with higher satisfaction, breaking ties by lower cost.
                if (left["satisfaction_score"], -left["annual_cost_usd"]) >= (
                    right["satisfaction_score"],
                    -right["annual_cost_usd"],
                ):
                    keeper, retire = left, right
                else:
                    keeper, retire = right, left
                gross_savings = retire["annual_cost_usd"]
                est_migration = gross_savings * mig_factor
                net_year1 = gross_savings - est_migration
                overlaps.append(
                    {
                        "pair": [left["name"], right["name"]],
                        "shared_capabilities": sorted(shared),
                        "overlap_ratio": round(overlap_ratio, 3),
                        "jaccard_similarity": round(jaccard, 3),
                        "recommended_keep": keeper["name"],
                        "recommended_retire": retire["name"],
                        "gross_annual_savings_usd": round(gross_savings, 2),
                        "estimated_migration_cost_usd": round(est_migration, 2),
                        "net_year1_savings_usd": round(net_year1, 2),
                    }
                )

    overlaps.sort(key=lambda item: item["gross_annual_savings_usd"], reverse=True)
    retired_names = {item["recommended_retire"] for item in overlaps}
    unique_gross = sum(sub["annual_cost_usd"] for sub in normalized if sub["name"] in retired_names)
    unique_net = unique_gross * (1.0 - mig_factor)

    return {
        "plugin_id": PLUGIN_ID,
        "subscriptions_analyzed": len(normalized),
        "overlap_pairs_count": len(overlaps),
        "potential_gross_annual_savings_usd": round(unique_gross, 2),
        "potential_net_year1_savings_usd": round(unique_net, 2),
        "overlaps": overlaps,
    }


def model_renewal_savings(
    seats: list[dict[str, Any]],
    tier_catalog: list[dict[str, Any]] | None = None,
    subscriptions: list[dict[str, Any]] | None = None,
    dormant_days_threshold: int = 45,
    target_negotiation_discount_pct: float = 10.0,
) -> dict[str, Any]:
    """Model combined annual renewal savings across all optimization levers."""
    disc_pct = _num(target_negotiation_discount_pct, "target_negotiation_discount_pct", minimum=0.0)
    if disc_pct > 60.0:
        raise ValueError("'target_negotiation_discount_pct' must be <= 60.")

    util = audit_seat_utilization(seats, dormant_days_threshold=dormant_days_threshold)
    current_annual = util["total_monthly_cost_usd"] * 12.0
    reclaim_annual = util["reclaimable_annual_cost_usd"]

    # Exclude already-reclaimed seats before calculating tier downgrades to avoid double counting.
    reclaimed_keys = {(c["user"], c["app"]) for c in util["reclaim_candidates"]}
    active_seats = [
        s for idx, s in enumerate(seats)
        if (str(s.get("user", f"user_{idx}")), str(s.get("app", "default"))) not in reclaimed_keys
    ]
    downgrade_annual = 0.0
    downgrade_report: dict[str, Any] | None = None
    if tier_catalog and active_seats:
        downgrade_report = recommend_tier_downgrades(active_seats, tier_catalog)
        downgrade_annual = downgrade_report["annual_savings_usd"]

    consolidation_annual = 0.0
    overlap_report: dict[str, Any] | None = None
    if subscriptions and len(subscriptions) >= 2:
        overlap_report = detect_overlapping_tools(subscriptions)
        consolidation_annual = overlap_report["potential_net_year1_savings_usd"]

    post_hygiene_annual = max(0.0, current_annual - reclaim_annual - downgrade_annual)
    negotiation_annual = post_hygiene_annual * (disc_pct / 100.0)
    total_annual_savings = reclaim_annual + downgrade_annual + consolidation_annual + negotiation_annual
    baseline_plus_subs = current_annual + (
        sum(_num(sub.get("annual_cost_usd", 0.0), "annual_cost_usd", minimum=0.0) for sub in subscriptions)
        if subscriptions
        else 0.0
    )
    savings_pct = (total_annual_savings / baseline_plus_subs * 100.0) if baseline_plus_subs > 0 else 0.0

    return {
        "plugin_id": PLUGIN_ID,
        "current_annual_seat_spend_usd": round(current_annual, 2),
        "savings_breakdown_usd": {
            "dormant_reclaim": round(reclaim_annual, 2),
            "tier_downgrades": round(downgrade_annual, 2),
            "tool_consolidation_net": round(consolidation_annual, 2),
            "renewal_negotiation": round(negotiation_annual, 2),
        },
        "total_annual_savings_usd": round(total_annual_savings, 2),
        "projected_savings_pct": round(savings_pct, 2),
        "utilization_summary": {
            "weighted_utilization_pct": util["weighted_utilization_pct"],
            "reclaim_count": len(util["reclaim_candidates"]),
        },
        "downgrade_count": downgrade_report["downgrade_count"] if downgrade_report else 0,
        "overlap_pairs_count": overlap_report["overlap_pairs_count"] if overlap_report else 0,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "audit_seat_utilization":
        return audit_seat_utilization(
            seats=args.get("seats", []),
            dormant_days_threshold=int(args.get("dormant_days_threshold", 45)),
            light_days_threshold=int(args.get("light_days_threshold", 14)),
            min_active_days_30d=int(args.get("min_active_days_30d", 5)),
        )
    if name == "recommend_tier_downgrades":
        return recommend_tier_downgrades(
            seats=args.get("seats", []),
            tier_catalog=args.get("tier_catalog", []),
        )
    if name == "detect_overlapping_tools":
        return detect_overlapping_tools(
            subscriptions=args.get("subscriptions", []),
            min_overlap_ratio=float(args.get("min_overlap_ratio", 0.5)),
            migration_cost_factor=float(args.get("migration_cost_factor", 0.15)),
        )
    if name == "model_renewal_savings":
        return model_renewal_savings(
            seats=args.get("seats", []),
            tier_catalog=args.get("tier_catalog"),
            subscriptions=args.get("subscriptions"),
            dormant_days_threshold=int(args.get("dormant_days_threshold", 45)),
            target_negotiation_discount_pct=float(args.get("target_negotiation_discount_pct", 10.0)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="SaaS Seat Utilization & Renewal Auditor CLI")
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
