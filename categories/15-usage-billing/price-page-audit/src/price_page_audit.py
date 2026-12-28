"""SaaS Pricing Tier Coherence & Margin QA (superai-price-page-audit).

Pure Python 3.12 stdlib MCP plugin auditing SaaS pricing tables for unit-price
inversions, cliff jumps, gross-margin floor violations, annual-discount parity,
and anchor balance.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

PLUGIN_ID = "superai-price-page-audit"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "audit_tier_coherence",
        "description": (
            "Audit ordered SaaS pricing tiers for unit-price inversions, steep "
            "price-jump cliffs, and non-monotonic feature/unit steps."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "tiers": {"type": "array", "items": {"type": "object"}},
                "max_jump_multiplier": {"type": "number", "exclusiveMinimum": 1.0, "default": 4.0},
            },
            "required": ["tiers"],
        },
    },
    {
        "name": "audit_tier_margins",
        "description": (
            "Check each pricing tier's gross margin against a target floor after "
            "unit COGS and payment processing fees."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "tiers": {"type": "array", "items": {"type": "object"}},
                "cogs_per_unit_usd": {"type": "number", "minimum": 0},
                "min_margin_pct": {"type": "number", "minimum": 0, "maximum": 99, "default": 70.0},
                "payment_fee_pct": {"type": "number", "minimum": 0, "maximum": 20, "default": 2.9},
            },
            "required": ["tiers", "cogs_per_unit_usd"],
        },
    },
    {
        "name": "check_annual_discount_parity",
        "description": (
            "Verify annual-billing discounts across tiers for parity, inversions, "
            "and excessive discounting."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "tiers": {"type": "array", "items": {"type": "object"}},
                "max_discount_spread_pct": {"type": "number", "minimum": 0, "default": 8.0},
                "max_allowed_discount_pct": {"type": "number", "minimum": 0, "maximum": 80, "default": 35.0},
            },
            "required": ["tiers"],
        },
    },
    {
        "name": "score_pricing_page",
        "description": (
            "Combine tier coherence, gross margin floors, and annual discount parity "
            "into a 0..100 pricing-page health scorecard."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "tiers": {"type": "array", "items": {"type": "object"}},
                "cogs_per_unit_usd": {"type": "number", "minimum": 0},
                "min_margin_pct": {"type": "number", "minimum": 0, "maximum": 99, "default": 70.0},
                "max_jump_multiplier": {"type": "number", "exclusiveMinimum": 1.0, "default": 4.0},
            },
            "required": ["tiers"],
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


def audit_tier_coherence(
    tiers: list[dict[str, Any]],
    max_jump_multiplier: float = 4.0,
) -> dict[str, Any]:
    """Detect unit-price inversions, non-monotonic units, and cliff jumps."""
    if not isinstance(tiers, list) or len(tiers) < 2:
        raise ValueError("'tiers' must contain at least 2 tier objects.")
    max_jump = _num(max_jump_multiplier, "max_jump_multiplier", minimum=1.01)

    issues: list[dict[str, Any]] = []
    summary: list[dict[str, Any]] = []
    prev_price: float | None = None
    prev_units: float | None = None
    prev_unit_price: float | None = None
    prev_name: str | None = None

    for idx, t in enumerate(tiers):
        if not isinstance(t, dict) or "name" not in t:
            raise ValueError(f"tiers[{idx}] must include 'name'.")
        name = str(t["name"])
        price = _num(t.get("monthly_price_usd", 0.0), f"{name}.monthly_price_usd", minimum=0.0)
        units = _num(t.get("included_units", 0.0), f"{name}.included_units", minimum=0.0)
        unit_price = (price / units) if (price > 0 and units > 0) else (0.0 if price == 0 else None)

        summary.append(
            {
                "name": name,
                "monthly_price_usd": round(price, 2),
                "included_units": round(units, 2),
                "unit_price_usd": round(unit_price, 6) if unit_price is not None else None,
            }
        )

        if prev_price is not None and prev_name is not None:
            if price < prev_price:
                issues.append({"code": "price_not_monotonic", "severity": "high", "from": prev_name, "to": name})
            if prev_units is not None and units < prev_units:
                issues.append({"code": "units_decrease", "severity": "high", "from": prev_name, "to": name})
            if prev_price > 0 and (price / prev_price) > max_jump:
                issues.append(
                    {
                        "code": "steep_price_cliff",
                        "severity": "medium",
                        "from": prev_name,
                        "to": name,
                        "jump_multiplier": round(price / prev_price, 2),
                    }
                )
            if (
                prev_unit_price is not None
                and prev_unit_price > 0
                and unit_price is not None
                and unit_price > prev_unit_price * 1.001
            ):
                issues.append(
                    {
                        "code": "unit_price_inversion",
                        "severity": "high",
                        "from": prev_name,
                        "to": name,
                        "prev_unit_price": round(prev_unit_price, 6),
                        "next_unit_price": round(unit_price, 6),
                    }
                )

        prev_price = price
        prev_units = units
        prev_unit_price = unit_price
        prev_name = name

    return {
        "plugin_id": PLUGIN_ID,
        "tiers_checked": len(tiers),
        "coherent": not any(i["severity"] == "high" for i in issues),
        "issue_count": len(issues),
        "issues": issues,
        "summary": summary,
    }


def audit_tier_margins(
    tiers: list[dict[str, Any]],
    cogs_per_unit_usd: float,
    min_margin_pct: float = 70.0,
    payment_fee_pct: float = 2.9,
) -> dict[str, Any]:
    """Audit gross margin percentage across paid tiers."""
    if not isinstance(tiers, list) or not tiers:
        raise ValueError("'tiers' must be a non-empty list.")
    cogs_u = _num(cogs_per_unit_usd, "cogs_per_unit_usd", minimum=0.0)
    floor = _num(min_margin_pct, "min_margin_pct", minimum=0.0, maximum=99.0)
    fee_pct = _num(payment_fee_pct, "payment_fee_pct", minimum=0.0, maximum=20.0)

    results: list[dict[str, Any]] = []
    breaches: list[str] = []

    for idx, t in enumerate(tiers):
        name = str(t.get("name", f"tier_{idx}"))
        price = _num(t.get("monthly_price_usd", 0.0), f"{name}.monthly_price_usd", minimum=0.0)
        units = _num(t.get("included_units", 0.0), f"{name}.included_units", minimum=0.0)
        if price == 0.0:
            results.append({"name": name, "free_tier": True, "cogs_usd": round(units * cogs_u, 2), "margin_pct": None, "meets_floor": True})
            continue

        cogs_total = units * cogs_u + price * (fee_pct / 100.0)
        gp = price - cogs_total
        margin = (gp / price) * 100.0
        meets = margin >= floor
        if not meets:
            breaches.append(name)
        results.append(
            {
                "name": name,
                "free_tier": False,
                "monthly_price_usd": round(price, 2),
                "cogs_usd": round(cogs_total, 2),
                "gross_profit_usd": round(gp, 2),
                "margin_pct": round(margin, 2),
                "meets_floor": meets,
            }
        )

    return {
        "plugin_id": PLUGIN_ID,
        "min_margin_pct": floor,
        "breach_count": len(breaches),
        "breaching_tiers": breaches,
        "all_meet_floor": len(breaches) == 0,
        "tiers": results,
    }


def check_annual_discount_parity(
    tiers: list[dict[str, Any]],
    max_discount_spread_pct: float = 8.0,
    max_allowed_discount_pct: float = 35.0,
) -> dict[str, Any]:
    """Check consistency of annual prepay discounts across tiers."""
    if not isinstance(tiers, list) or not tiers:
        raise ValueError("'tiers' must be a non-empty list.")
    spread_cap = _num(max_discount_spread_pct, "max_discount_spread_pct", minimum=0.0)
    disc_cap = _num(max_allowed_discount_pct, "max_allowed_discount_pct", minimum=0.0, maximum=80.0)

    checked: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    discounts: list[float] = []

    for t in tiers:
        name = str(t.get("name", "unnamed"))
        monthly = _num(t.get("monthly_price_usd", 0.0), f"{name}.monthly_price_usd", minimum=0.0)
        if monthly <= 0.0 or "annual_monthly_equiv_usd" not in t:
            continue
        annual_eq = _num(t["annual_monthly_equiv_usd"], f"{name}.annual_monthly_equiv_usd", minimum=0.0)
        disc_pct = ((monthly - annual_eq) / monthly) * 100.0
        discounts.append(disc_pct)
        if disc_pct < 0:
            issues.append({"code": "annual_more_expensive", "severity": "high", "tier": name, "discount_pct": round(disc_pct, 2)})
        elif disc_pct > disc_cap:
            issues.append({"code": "excessive_annual_discount", "severity": "medium", "tier": name, "discount_pct": round(disc_pct, 2)})
        checked.append({"tier": name, "monthly_usd": round(monthly, 2), "annual_equiv_usd": round(annual_eq, 2), "discount_pct": round(disc_pct, 2)})

    spread = (max(discounts) - min(discounts)) if len(discounts) >= 2 else 0.0
    if spread > spread_cap:
        issues.append({"code": "discount_parity_spread", "severity": "medium", "spread_pct": round(spread, 2)})

    return {
        "plugin_id": PLUGIN_ID,
        "tiers_with_annual": len(checked),
        "discount_spread_pct": round(spread, 2),
        "parity_ok": len(issues) == 0,
        "issues": issues,
        "tiers": checked,
    }


def score_pricing_page(
    tiers: list[dict[str, Any]],
    cogs_per_unit_usd: float | None = None,
    min_margin_pct: float = 70.0,
    max_jump_multiplier: float = 4.0,
) -> dict[str, Any]:
    """Compute a unified 0..100 pricing-page health scorecard."""
    coherence = audit_tier_coherence(tiers, max_jump_multiplier=max_jump_multiplier)
    margins = audit_tier_margins(tiers, cogs_per_unit_usd=cogs_per_unit_usd, min_margin_pct=min_margin_pct) if cogs_per_unit_usd is not None else None
    parity = check_annual_discount_parity(tiers)

    penalty = sum(20 if i["severity"] == "high" else 8 for i in coherence["issues"])
    if margins:
        penalty += margins["breach_count"] * 15
    penalty += sum(15 if i["severity"] == "high" else 6 for i in parity["issues"])
    if len(tiers) == 3:
        bonus = 0
    elif len(tiers) > 5:
        penalty += 8
        bonus = 0
    else:
        bonus = 0
    score = max(0, min(100, 100 - penalty + bonus))

    return {
        "plugin_id": PLUGIN_ID,
        "health_score": score,
        "grade": "A" if score >= 90 else ("B" if score >= 75 else ("C" if score >= 60 else "D")),
        "coherence": coherence,
        "margins": margins,
        "annual_parity": parity,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "audit_tier_coherence":
        return audit_tier_coherence(
            tiers=args.get("tiers", []),
            max_jump_multiplier=float(args.get("max_jump_multiplier", 4.0)),
        )
    if name == "audit_tier_margins":
        return audit_tier_margins(
            tiers=args.get("tiers", []),
            cogs_per_unit_usd=args.get("cogs_per_unit_usd", 0),
            min_margin_pct=float(args.get("min_margin_pct", 70.0)),
            payment_fee_pct=float(args.get("payment_fee_pct", 2.9)),
        )
    if name == "check_annual_discount_parity":
        return check_annual_discount_parity(
            tiers=args.get("tiers", []),
            max_discount_spread_pct=float(args.get("max_discount_spread_pct", 8.0)),
            max_allowed_discount_pct=float(args.get("max_allowed_discount_pct", 35.0)),
        )
    if name == "score_pricing_page":
        return score_pricing_page(
            tiers=args.get("tiers", []),
            cogs_per_unit_usd=args.get("cogs_per_unit_usd"),
            min_margin_pct=float(args.get("min_margin_pct", 70.0)),
            max_jump_multiplier=float(args.get("max_jump_multiplier", 4.0)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="SaaS Pricing Tier Coherence & Margin QA CLI")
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
