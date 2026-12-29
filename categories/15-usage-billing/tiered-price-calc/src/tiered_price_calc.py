"""SaaS Graduated, Volume & Hybrid Pricing Engine (superai-tiered-price-calc).

Pure Python 3.12 stdlib MCP plugin computing graduated, volume, stairstep, and
hybrid overage SaaS charges with exact Decimal math, proration, coupons, tax
rounding, and tier migration previews.
"""

from __future__ import annotations

import argparse
import decimal
import json
import sys
from typing import Any

PLUGIN_ID = "superai-tiered-price-calc"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "calculate_tiered_charge",
        "description": (
            "Calculate usage charges under graduated, volume, stairstep, or "
            "hybrid_overage pricing models with line-by-line breakdowns."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "quantity": {"type": "number", "minimum": 0},
                "model": {
                    "type": "string",
                    "enum": ["graduated", "volume", "stairstep", "hybrid_overage"],
                    "default": "graduated",
                },
                "tiers": {"type": "array", "items": {"type": "object"}},
                "base_fee": {"type": "number", "minimum": 0, "default": 0.0},
                "included_units": {"type": "number", "minimum": 0, "default": 0.0},
                "overage_unit_price": {"type": "number", "minimum": 0, "default": 0.0},
            },
            "required": ["quantity"],
        },
    },
    {
        "name": "build_invoice_total",
        "description": (
            "Compute a final invoice applying proration, percentage/fixed coupons, "
            "and tax with exact half-up cent rounding."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "subtotal": {"type": "number", "minimum": 0},
                "coupon_pct": {"type": "number", "minimum": 0, "maximum": 100, "default": 0.0},
                "coupon_fixed": {"type": "number", "minimum": 0, "default": 0.0},
                "proration_factor": {"type": "number", "minimum": 0, "maximum": 1, "default": 1.0},
                "tax_rate_pct": {"type": "number", "minimum": 0, "maximum": 50, "default": 0.0},
                "currency": {"type": "string", "default": "USD"},
            },
            "required": ["subtotal"],
        },
    },
    {
        "name": "calculate_proration",
        "description": (
            "Compute unused credit on the old plan and prorated charge on the new "
            "plan for mid-cycle upgrades or downgrades."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_plan_price": {"type": "number", "minimum": 0},
                "new_plan_price": {"type": "number", "minimum": 0},
                "days_remaining": {"type": "integer", "minimum": 0},
                "cycle_days": {"type": "integer", "minimum": 1, "default": 30},
            },
            "required": ["old_plan_price", "new_plan_price", "days_remaining"],
        },
    },
    {
        "name": "preview_tier_migration",
        "description": (
            "Compare monthly charges for a usage quantity across multiple candidate "
            "pricing plan configurations."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "quantity": {"type": "number", "minimum": 0},
                "plans": {"type": "array", "items": {"type": "object"}},
                "tax_rate_pct": {"type": "number", "minimum": 0, "maximum": 50, "default": 0.0},
            },
            "required": ["quantity", "plans"],
        },
    },
]


def _dec(val: Any, name: str, minimum: decimal.Decimal | None = None) -> decimal.Decimal:
    try:
        out = decimal.Decimal(str(val))
    except (decimal.InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(f"Field '{name}' must be a valid decimal.") from exc
    if not out.is_finite():
        raise ValueError(f"Field '{name}' must be finite.")
    if minimum is not None and out < minimum:
        raise ValueError(f"Field '{name}' must be >= {minimum}.")
    return out


def _cents(val: decimal.Decimal) -> float:
    return float(val.quantize(decimal.Decimal("0.01"), rounding=decimal.ROUND_HALF_UP))


def _d4(val: decimal.Decimal) -> float:
    return float(val.quantize(decimal.Decimal("0.0001"), rounding=decimal.ROUND_HALF_UP))


def _validate_tiers(tiers: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    if not isinstance(tiers, list) or not tiers:
        raise ValueError("'tiers' must be a non-empty list for this pricing model.")
    normalized: list[dict[str, Any]] = []
    prev_limit = decimal.Decimal("0")
    for idx, t in enumerate(tiers):
        if not isinstance(t, dict):
            raise ValueError(f"tiers[{idx}] must be an object.")
        raw_up_to = t.get("up_to")
        up_to = None if raw_up_to is None else _dec(raw_up_to, f"tiers[{idx}].up_to", decimal.Decimal("0"))
        if up_to is not None and up_to <= prev_limit and idx > 0:
            raise ValueError("Tier 'up_to' limits must be strictly increasing.")
        if up_to is not None:
            prev_limit = up_to
        unit_price = _dec(t.get("unit_price", 0), f"tiers[{idx}].unit_price", decimal.Decimal("0"))
        flat_fee = _dec(t.get("flat_fee", 0), f"tiers[{idx}].flat_fee", decimal.Decimal("0"))
        normalized.append({"up_to": up_to, "unit_price": unit_price, "flat_fee": flat_fee})
    return normalized


def calculate_tiered_charge(
    quantity: float,
    model: str = "graduated",
    tiers: list[dict[str, Any]] | None = None,
    base_fee: float = 0.0,
    included_units: float = 0.0,
    overage_unit_price: float = 0.0,
) -> dict[str, Any]:
    """Calculate SaaS charges across graduated, volume, stairstep, or hybrid_overage."""
    qty = _dec(quantity, "quantity", decimal.Decimal("0"))
    pricing_model = model.lower().strip()
    if pricing_model not in {"graduated", "volume", "stairstep", "hybrid_overage"}:
        raise ValueError(f"Unsupported pricing model: {model!r}.")

    total = decimal.Decimal("0")
    breakdown: list[dict[str, Any]] = []

    if pricing_model == "hybrid_overage":
        base = _dec(base_fee, "base_fee", decimal.Decimal("0"))
        included = _dec(included_units, "included_units", decimal.Decimal("0"))
        over_rate = _dec(overage_unit_price, "overage_unit_price", decimal.Decimal("0"))
        overage_qty = max(decimal.Decimal("0"), qty - included)
        overage_cost = overage_qty * over_rate
        total = base + overage_cost
        breakdown.append({"band": "base_commitment", "units": _d4(min(qty, included)), "amount": _cents(base)})
        if overage_qty > 0:
            breakdown.append(
                {
                    "band": "overage",
                    "units": _d4(overage_qty),
                    "unit_price": _d4(over_rate),
                    "amount": _cents(overage_cost),
                }
            )
    else:
        parsed_tiers = _validate_tiers(tiers)
        if pricing_model == "graduated":
            remaining = qty
            prev = decimal.Decimal("0")
            for idx, tier in enumerate(parsed_tiers):
                if remaining <= 0:
                    break
                up_to = tier["up_to"]
                span = remaining if up_to is None else max(decimal.Decimal("0"), up_to - prev)
                used = min(remaining, span)
                charge = used * tier["unit_price"] + tier["flat_fee"]
                total += charge
                breakdown.append(
                    {
                        "tier_index": idx,
                        "units": _d4(used),
                        "unit_price": _d4(tier["unit_price"]),
                        "flat_fee": _cents(tier["flat_fee"]),
                        "amount": _cents(charge),
                    }
                )
                remaining -= used
                if up_to is not None:
                    prev = up_to
        elif pricing_model == "volume":
            selected = parsed_tiers[-1]
            for tier in parsed_tiers:
                if tier["up_to"] is None or qty <= tier["up_to"]:
                    selected = tier
                    break
            total = qty * selected["unit_price"] + selected["flat_fee"]
            breakdown.append(
                {
                    "units": _d4(qty),
                    "unit_price": _d4(selected["unit_price"]),
                    "flat_fee": _cents(selected["flat_fee"]),
                    "amount": _cents(total),
                }
            )
        else:  # stairstep / flat package fee
            selected = parsed_tiers[-1]
            for tier in parsed_tiers:
                if tier["up_to"] is None or qty <= tier["up_to"]:
                    selected = tier
                    break
            total = selected["flat_fee"]
            breakdown.append(
                {
                    "units": _d4(qty),
                    "package_up_to": _d4(selected["up_to"]) if selected["up_to"] is not None else None,
                    "flat_fee": _cents(selected["flat_fee"]),
                    "amount": _cents(total),
                }
            )

    effective_unit = (total / qty) if qty > 0 else decimal.Decimal("0")
    return {
        "plugin_id": PLUGIN_ID,
        "model": pricing_model,
        "quantity": _d4(qty),
        "subtotal": _cents(total),
        "effective_unit_price": _d4(effective_unit),
        "breakdown": breakdown,
    }


def build_invoice_total(
    subtotal: float,
    coupon_pct: float = 0.0,
    coupon_fixed: float = 0.0,
    proration_factor: float = 1.0,
    tax_rate_pct: float = 0.0,
    currency: str = "USD",
) -> dict[str, Any]:
    """Apply proration, coupons, and tax rounding to produce a final invoice total."""
    sub = _dec(subtotal, "subtotal", decimal.Decimal("0"))
    c_pct = _dec(coupon_pct, "coupon_pct", decimal.Decimal("0"))
    c_fix = _dec(coupon_fixed, "coupon_fixed", decimal.Decimal("0"))
    pro = _dec(proration_factor, "proration_factor", decimal.Decimal("0"))
    tax = _dec(tax_rate_pct, "tax_rate_pct", decimal.Decimal("0"))
    if c_pct > 100 or pro > 1 or tax > 50:
        raise ValueError("Discount, proration, or tax rate exceeds allowed bounds.")

    prorated = sub * pro
    pct_discount = prorated * (c_pct / decimal.Decimal("100"))
    after_pct = max(decimal.Decimal("0"), prorated - pct_discount)
    fixed_discount = min(after_pct, c_fix)
    taxable = max(decimal.Decimal("0"), after_pct - fixed_discount)
    tax_amount = taxable * (tax / decimal.Decimal("100"))
    grand_total = taxable + tax_amount

    return {
        "plugin_id": PLUGIN_ID,
        "currency": str(currency).upper().strip(),
        "original_subtotal": _cents(sub),
        "prorated_subtotal": _cents(prorated),
        "percentage_discount": _cents(pct_discount),
        "fixed_discount": _cents(fixed_discount),
        "taxable_amount": _cents(taxable),
        "tax_amount": _cents(tax_amount),
        "total_due": _cents(grand_total),
    }


def calculate_proration(
    old_plan_price: float,
    new_plan_price: float,
    days_remaining: int,
    cycle_days: int = 30,
) -> dict[str, Any]:
    """Compute mid-cycle upgrade/downgrade proration credit and net adjustment."""
    old_p = _dec(old_plan_price, "old_plan_price", decimal.Decimal("0"))
    new_p = _dec(new_plan_price, "new_plan_price", decimal.Decimal("0"))
    if cycle_days < 1:
        raise ValueError("'cycle_days' must be >= 1.")
    if days_remaining < 0 or days_remaining > cycle_days:
        raise ValueError("'days_remaining' must be between 0 and cycle_days.")

    factor = decimal.Decimal(str(days_remaining)) / decimal.Decimal(str(cycle_days))
    unused_credit = old_p * factor
    new_charge = new_p * factor
    net_due = new_charge - unused_credit

    direction = "upgrade" if new_p > old_p else ("downgrade" if new_p < old_p else "no_change")
    return {
        "plugin_id": PLUGIN_ID,
        "direction": direction,
        "days_remaining": int(days_remaining),
        "cycle_days": int(cycle_days),
        "proration_factor": _d4(factor),
        "unused_old_credit": _cents(unused_credit),
        "prorated_new_charge": _cents(new_charge),
        "net_amount_due": _cents(net_due),
        "credit_carryover": _cents(max(decimal.Decimal("0"), -net_due)),
    }


def preview_tier_migration(
    quantity: float,
    plans: list[dict[str, Any]],
    tax_rate_pct: float = 0.0,
) -> dict[str, Any]:
    """Compare a usage volume across multiple pricing plan definitions."""
    if not isinstance(plans, list) or not plans:
        raise ValueError("'plans' must be a non-empty list.")

    previews: list[dict[str, Any]] = []
    for idx, plan in enumerate(plans):
        if not isinstance(plan, dict) or "name" not in plan:
            raise ValueError(f"plans[{idx}] must include 'name'.")
        charge = calculate_tiered_charge(
            quantity=quantity,
            model=str(plan.get("model", "graduated")),
            tiers=plan.get("tiers"),
            base_fee=float(plan.get("base_fee", 0.0)),
            included_units=float(plan.get("included_units", 0.0)),
            overage_unit_price=float(plan.get("overage_unit_price", 0.0)),
        )
        inv = build_invoice_total(subtotal=charge["subtotal"], tax_rate_pct=tax_rate_pct)
        previews.append(
            {
                "plan": str(plan["name"]),
                "model": charge["model"],
                "subtotal": charge["subtotal"],
                "tax_amount": inv["tax_amount"],
                "total_due": inv["total_due"],
                "effective_unit_price": charge["effective_unit_price"],
            }
        )

    previews.sort(key=lambda item: item["total_due"])
    cheapest = previews[0]
    most_expensive = previews[-1]
    return {
        "plugin_id": PLUGIN_ID,
        "quantity": float(quantity),
        "recommended_plan": cheapest["plan"],
        "lowest_total_due": cheapest["total_due"],
        "max_savings_vs_highest": _cents(decimal.Decimal(str(most_expensive["total_due"])) - decimal.Decimal(str(cheapest["total_due"]))),
        "plans": previews,
    }


def handle_tool_call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP tool call by name."""
    args = arguments or {}
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    if name == "calculate_tiered_charge":
        return calculate_tiered_charge(
            quantity=args.get("quantity", 0),
            model=args.get("model", "graduated"),
            tiers=args.get("tiers"),
            base_fee=float(args.get("base_fee", 0.0)),
            included_units=float(args.get("included_units", 0.0)),
            overage_unit_price=float(args.get("overage_unit_price", 0.0)),
        )
    if name == "build_invoice_total":
        return build_invoice_total(
            subtotal=args.get("subtotal", 0),
            coupon_pct=float(args.get("coupon_pct", 0.0)),
            coupon_fixed=float(args.get("coupon_fixed", 0.0)),
            proration_factor=float(args.get("proration_factor", 1.0)),
            tax_rate_pct=float(args.get("tax_rate_pct", 0.0)),
            currency=str(args.get("currency", "USD")),
        )
    if name == "calculate_proration":
        return calculate_proration(
            old_plan_price=args.get("old_plan_price", 0),
            new_plan_price=args.get("new_plan_price", 0),
            days_remaining=int(args.get("days_remaining", 0)),
            cycle_days=int(args.get("cycle_days", 30)),
        )
    if name == "preview_tier_migration":
        return preview_tier_migration(
            quantity=args.get("quantity", 0),
            plans=args.get("plans", []),
            tax_rate_pct=float(args.get("tax_rate_pct", 0.0)),
        )
    raise ValueError(f"Unknown tool: {name!r}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point supporting --list-tools and --tool execution."""
    parser = argparse.ArgumentParser(description="SaaS Graduated, Volume & Hybrid Pricing Engine CLI")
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
