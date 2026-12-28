"""Marketplace revenue-share, bundle pricing, and creator-payout simulator.

Pure Python 3.12 standard library implementation with zero network calls.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PLUGIN_ID = "superai-plugin-price-calc"

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "simulate_revenue_share",
        "description": "Compute platform share, payment fees, creator payout, and effective take rate.",
        "inputSchema": {
            "type": "object",
            "required": ["gross_revenue"],
            "properties": {
                "gross_revenue": {"type": "number"},
                "platform_fee_pct": {"type": "number"},
                "payment_fee_pct": {"type": "number"},
                "fixed_fee_per_tx": {"type": "number"},
                "tx_count": {"type": "integer"},
                "refund_rate_pct": {"type": "number"},
            },
        },
    },
    {
        "name": "price_bundle_tiers",
        "description": "Compare standalone vs bundle pricing, gross margin, and break-even conversion lift.",
        "inputSchema": {
            "type": "object",
            "required": ["items", "bundle_discount_pct"],
            "properties": {
                "items": {"type": "array"},
                "bundle_discount_pct": {"type": "number"},
            },
        },
    },
    {
        "name": "project_creator_payouts",
        "description": "Project monthly creator payouts across seat and usage tiers.",
        "inputSchema": {
            "type": "object",
            "required": ["tiers"],
            "properties": {
                "tiers": {"type": "array"},
                "platform_fee_pct": {"type": "number"},
                "annual_discount_pct": {"type": "number"},
            },
        },
    },
    {
        "name": "optimize_bundle_discount",
        "description": "Sweep bundle discount percentages to maximize savings while keeping a margin floor.",
        "inputSchema": {
            "type": "object",
            "required": ["items"],
            "properties": {
                "items": {"type": "array"},
                "min_margin_pct": {"type": "number"},
                "max_discount_pct": {"type": "number"},
                "step_pct": {"type": "number"},
            },
        },
    },
    {
        "name": "render_pricing_report",
        "description": "Render a Markdown marketplace pricing, margin, and payout summary.",
        "inputSchema": {
            "type": "object",
            "required": ["items", "bundle_discount_pct"],
            "properties": {
                "items": {"type": "array"},
                "bundle_discount_pct": {"type": "number"},
                "platform_fee_pct": {"type": "number"},
                "title": {"type": "string"},
            },
        },
    },
]


def _num(val: Any, name: str, lo: float = 0.0, hi: float | None = None) -> float:
    x = float(val)
    if x < lo or (hi is not None and x > hi):
        bound = f"[{lo}, {hi}]" if hi is not None else f">= {lo}"
        raise ValueError(f"{name} must be in {bound}.")
    return x


def _tool_simulate_revenue_share(args: dict[str, Any]) -> dict[str, Any]:
    gross = _num(args.get("gross_revenue", 0), "gross_revenue", 0.0)
    plat_pct = _num(args.get("platform_fee_pct", 15.0), "platform_fee_pct", 0.0, 100.0)
    pay_pct = _num(args.get("payment_fee_pct", 2.9), "payment_fee_pct", 0.0, 100.0)
    fixed_fee = _num(args.get("fixed_fee_per_tx", 0.30), "fixed_fee_per_tx", 0.0)
    tx_count = max(0, int(args.get("tx_count", 0)))
    refund_pct = _num(args.get("refund_rate_pct", 0.0), "refund_rate_pct", 0.0, 100.0)

    refunds = gross * (refund_pct / 100.0)
    net_sales = max(0.0, gross - refunds)
    payment_fee = net_sales * (pay_pct / 100.0) + fixed_fee * tx_count
    platform_fee = net_sales * (plat_pct / 100.0)
    creator_payout = max(0.0, net_sales - payment_fee - platform_fee)
    eff_take_rate = (100.0 * (net_sales - creator_payout) / net_sales) if net_sales > 0 else 0.0

    return {
        "gross_revenue": round(gross, 2),
        "refunds": round(refunds, 2),
        "net_sales": round(net_sales, 2),
        "payment_fee": round(payment_fee, 2),
        "platform_fee": round(platform_fee, 2),
        "creator_payout": round(creator_payout, 2),
        "effective_take_rate_pct": round(eff_take_rate, 2),
    }


def _bundle_calc(items: list[dict[str, Any]], discount_pct: float) -> dict[str, Any]:
    if not items:
        raise ValueError("'items' must be a non-empty list.")
    standalone_rev = 0.0
    total_cost = 0.0
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            raise ValueError(f"Item #{idx} must be an object.")
        price = _num(item.get("price", 0), f"items[{idx}].price", 0.0)
        cost = _num(item.get("unit_cost", 0), f"items[{idx}].unit_cost", 0.0)
        standalone_rev += price
        total_cost += cost
    if standalone_rev <= 0:
        raise ValueError("Total standalone price must be > 0.")

    bundle_price = standalone_rev * (1.0 - discount_pct / 100.0)
    standalone_profit = standalone_rev - total_cost
    bundle_profit = bundle_price - total_cost
    standalone_margin = 100.0 * standalone_profit / standalone_rev
    bundle_margin = 100.0 * bundle_profit / bundle_price if bundle_price > 0 else -100.0
    breakeven_lift = ((standalone_profit / bundle_profit) - 1.0) * 100.0 if bundle_profit > 0 and standalone_profit > 0 else None

    return {
        "item_count": len(items),
        "standalone_total": round(standalone_rev, 2),
        "bundle_discount_pct": round(discount_pct, 2),
        "bundle_price": round(bundle_price, 2),
        "buyer_savings": round(standalone_rev - bundle_price, 2),
        "total_unit_cost": round(total_cost, 2),
        "standalone_margin_pct": round(standalone_margin, 2),
        "bundle_margin_pct": round(bundle_margin, 2),
        "breakeven_conversion_lift_pct": round(breakeven_lift, 2) if breakeven_lift is not None else None,
    }


def _tool_price_bundle_tiers(args: dict[str, Any]) -> dict[str, Any]:
    items = args.get("items")
    if not isinstance(items, list):
        raise ValueError("'items' must be a list.")
    disc = _num(args.get("bundle_discount_pct", 0), "bundle_discount_pct", 0.0, 99.0)
    return _bundle_calc(items, disc)


def _tool_project_creator_payouts(args: dict[str, Any]) -> dict[str, Any]:
    tiers = args.get("tiers")
    if not isinstance(tiers, list):
        raise ValueError("'tiers' must be a list.")
    plat_pct = _num(args.get("platform_fee_pct", 15.0), "platform_fee_pct", 0.0, 100.0)
    annual_disc = _num(args.get("annual_discount_pct", 20.0), "annual_discount_pct", 0.0, 90.0)

    breakdown: list[dict[str, Any]] = []
    total_mrr = 0.0
    total_payout = 0.0
    for idx, tier in enumerate(tiers):
        if not isinstance(tier, dict):
            raise ValueError(f"Tier #{idx} must be an object.")
        name = str(tier.get("name") or f"tier-{idx + 1}").strip()
        seats = max(0, int(tier.get("subscribers", 0)))
        price = _num(tier.get("monthly_price", 0), f"tiers[{idx}].monthly_price", 0.0)
        usage_rev = _num(tier.get("usage_revenue", 0), f"tiers[{idx}].usage_revenue", 0.0)
        annual_share = _num(tier.get("annual_share_pct", 0), f"tiers[{idx}].annual_share_pct", 0.0, 100.0) / 100.0
        eff_sub_rev = seats * price * ((1.0 - annual_share) + annual_share * (1.0 - annual_disc / 100.0))
        tier_mrr = eff_sub_rev + usage_rev
        tier_payout = tier_mrr * (1.0 - plat_pct / 100.0)
        total_mrr += tier_mrr
        total_payout += tier_payout
        breakdown.append(
            {
                "name": name,
                "subscribers": seats,
                "monthly_revenue": round(tier_mrr, 2),
                "platform_fee": round(tier_mrr - tier_payout, 2),
                "creator_payout": round(tier_payout, 2),
            }
        )

    return {
        "tiers": breakdown,
        "summary": {
            "tier_count": len(breakdown),
            "total_mrr": round(total_mrr, 2),
            "total_arr": round(total_mrr * 12.0, 2),
            "total_creator_payout_monthly": round(total_payout, 2),
            "total_platform_revenue_monthly": round(total_mrr - total_payout, 2),
        },
    }


def _tool_optimize_bundle_discount(args: dict[str, Any]) -> dict[str, Any]:
    items = args.get("items")
    if not isinstance(items, list):
        raise ValueError("'items' must be a list.")
    min_margin = _num(args.get("min_margin_pct", 50.0), "min_margin_pct", -100.0, 99.0)
    max_disc = _num(args.get("max_discount_pct", 50.0), "max_discount_pct", 0.0, 95.0)
    step = _num(args.get("step_pct", 5.0), "step_pct", 0.5, 50.0)

    candidates: list[dict[str, Any]] = []
    disc = 0.0
    while disc <= max_disc + 1e-9:
        calc = _bundle_calc(items, disc)
        feasible = calc["bundle_margin_pct"] >= min_margin
        candidates.append(
            {
                "discount_pct": round(disc, 2),
                "bundle_price": calc["bundle_price"],
                "bundle_margin_pct": calc["bundle_margin_pct"],
                "feasible": feasible,
            }
        )
        disc += step

    feasible_list = [c for c in candidates if c["feasible"]]
    recommended = feasible_list[-1] if feasible_list else None
    return {
        "min_margin_pct": min_margin,
        "recommended": recommended,
        "candidates": candidates,
    }


def _tool_render_pricing_report(args: dict[str, Any]) -> dict[str, Any]:
    bundle = _tool_price_bundle_tiers(args)
    rev = _tool_simulate_revenue_share(
        {
            "gross_revenue": bundle["bundle_price"],
            "platform_fee_pct": args.get("platform_fee_pct", 15.0),
            "tx_count": 1,
        }
    )
    title = str(args.get("title") or "Marketplace Pricing & Margin Report").strip()
    lines = [
        f"# {title}",
        "",
        f"- Standalone total: **${bundle['standalone_total']:.2f}** -> Bundle ({bundle['bundle_discount_pct']}% off): **${bundle['bundle_price']:.2f}**",
        f"- Gross margin: standalone `{bundle['standalone_margin_pct']}%` | bundle `{bundle['bundle_margin_pct']}%`",
        f"- Per-bundle payout (after fees): **${rev['creator_payout']:.2f}** (effective take rate `{rev['effective_take_rate_pct']}%`)",
    ]
    if bundle["breakeven_conversion_lift_pct"] is not None:
        lines.append(f"- Break-even conversion lift: **+{bundle['breakeven_conversion_lift_pct']}%**")
    return {"markdown": "\n".join(lines) + "\n", "bundle": bundle, "payout": rev}


_DISPATCH = {
    "simulate_revenue_share": _tool_simulate_revenue_share,
    "price_bundle_tiers": _tool_price_bundle_tiers,
    "project_creator_payouts": _tool_project_creator_payouts,
    "optimize_bundle_discount": _tool_optimize_bundle_discount,
    "render_pricing_report": _tool_render_pricing_report,
}


def handle_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch a tool call and return a standardized envelope."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"ok": False, "error": f"Unknown tool: {name}"}
    payload = {} if args is None else args
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Tool arguments must be a JSON object."}
    try:
        result = handler(payload)
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "plugin_id": PLUGIN_ID, "tool": name, "result": result}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools and --tool <name> --args '<json>'."""
    parser = argparse.ArgumentParser(prog="plugin-price-calc")
    parser.add_argument("--list-tools", action="store_true", help="List available tools as JSON.")
    parser.add_argument("--tool", type=str, help="Tool name to invoke.")
    parser.add_argument("--args", type=str, default="{}", help="JSON object of tool arguments.")
    ns = parser.parse_args(argv)
    if ns.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not ns.tool:
        print(json.dumps({"ok": False, "error": "Specify --list-tools or --tool <name>."}))
        return 2
    try:
        parsed_args = json.loads(ns.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON for --args: {exc.msg}"}))
        return 2
    response = handle_tool(ns.tool, parsed_args)
    print(json.dumps(response, ensure_ascii=False, indent=2))
    return 0 if response.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
