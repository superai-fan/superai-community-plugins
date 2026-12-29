"""Pure-stdlib plugin invocation metering, overage, and exact Decimal billing aggregator."""

from __future__ import annotations

import argparse
import json
import sys
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

PLUGIN_ID = "superai-plugin-usage-meter"

_TIER_PLANS: dict[str, dict[str, Any]] = {
    "starter": {
        "base_fee": Decimal("0.00"),
        "included_calls": 10_000,
        "included_cu": 1_000,
        "included_mb": 250,
    },
    "growth": {
        "base_fee": Decimal("49.00"),
        "included_calls": 100_000,
        "included_cu": 10_000,
        "included_mb": 2_000,
    },
    "enterprise": {
        "base_fee": Decimal("299.00"),
        "included_calls": 1_000_000,
        "included_cu": 100_000,
        "included_mb": 20_000,
    },
}

_UNIT_RATES: dict[str, Decimal] = {
    "call_per_1k": Decimal("0.50"),
    "cu_per_100": Decimal("0.20"),
    "mb_per_100": Decimal("0.10"),
}

TOOL_SPEC: list[dict[str, Any]] = [
    {
        "name": "rollup_usage_events",
        "description": "Aggregate raw invocation events per tenant and per plugin.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "events": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["events"],
        },
    },
    {
        "name": "evaluate_tier_overages",
        "description": "Compare tenant usage totals against included tier quotas.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tier": {"type": "string", "enum": sorted(_TIER_PLANS.keys())},
                "calls": {"type": "integer"},
                "compute_units": {"type": "number"},
                "bytes_mb": {"type": "number"},
            },
            "required": ["tier", "calls"],
        },
    },
    {
        "name": "calculate_invoice_lines",
        "description": "Compute exact Decimal itemized invoice lines, tax, and total for a tenant.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tenant": {"type": "string"},
                "tier": {"type": "string", "enum": sorted(_TIER_PLANS.keys())},
                "calls": {"type": "integer"},
                "compute_units": {"type": "number"},
                "bytes_mb": {"type": "number"},
                "tax_rate": {"type": "number"},
            },
            "required": ["tenant", "tier", "calls"],
        },
    },
    {
        "name": "forecast_monthly_bill",
        "description": "Extrapolate month-to-date usage to end-of-cycle projected spend.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tenant": {"type": "string"},
                "tier": {"type": "string", "enum": sorted(_TIER_PLANS.keys())},
                "elapsed_days": {"type": "integer"},
                "cycle_days": {"type": "integer"},
                "calls": {"type": "integer"},
                "compute_units": {"type": "number"},
                "bytes_mb": {"type": "number"},
                "budget": {"type": "number"},
            },
            "required": ["tenant", "tier", "elapsed_days", "calls"],
        },
    },
    {
        "name": "render_usage_invoice_md",
        "description": "Render a clean Markdown itemized invoice and overage summary.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tenant": {"type": "string"},
                "tier": {"type": "string", "enum": sorted(_TIER_PLANS.keys())},
                "calls": {"type": "integer"},
                "compute_units": {"type": "number"},
                "bytes_mb": {"type": "number"},
                "tax_rate": {"type": "number"},
            },
            "required": ["tenant", "tier", "calls"],
        },
    },
]


def _money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def rollup_usage_events(events: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate raw plugin invocation events by tenant and plugin."""
    if not isinstance(events, list):
        raise ValueError("events must be a list of usage event objects")
    by_tenant: dict[str, dict[str, Any]] = {}
    by_plugin: dict[str, dict[str, Any]] = {}

    for ev in events:
        if not isinstance(ev, dict):
            raise ValueError("Each event must be an object")
        tenant = str(ev.get("tenant", "default")).strip()
        pid = str(ev.get("plugin_id", "unknown")).strip()
        calls = max(0, int(ev.get("calls", 0)))
        bytes_io = max(0, int(ev.get("bytes_io", 0)))
        compute_ms = max(0.0, float(ev.get("compute_ms", 0.0)))
        p95_ms = max(0.0, float(ev.get("p95_ms", 0.0)))
        cu = round(compute_ms / 100.0, 2)

        tb = by_tenant.setdefault(tenant, {"calls": 0, "bytes_io": 0, "compute_units": 0.0, "max_p95_ms": 0.0})
        tb["calls"] += calls
        tb["bytes_io"] += bytes_io
        tb["compute_units"] = round(tb["compute_units"] + cu, 2)
        tb["max_p95_ms"] = max(tb["max_p95_ms"], p95_ms)

        pb = by_plugin.setdefault(pid, {"calls": 0, "bytes_io": 0, "compute_units": 0.0, "max_p95_ms": 0.0})
        pb["calls"] += calls
        pb["bytes_io"] += bytes_io
        pb["compute_units"] = round(pb["compute_units"] + cu, 2)
        pb["max_p95_ms"] = max(pb["max_p95_ms"], p95_ms)

    for bucket in by_tenant.values():
        bucket["bytes_mb"] = round(bucket["bytes_io"] / 1_000_000.0, 3)

    return {
        "event_count": len(events),
        "tenant_count": len(by_tenant),
        "plugin_count": len(by_plugin),
        "by_tenant": dict(sorted(by_tenant.items())),
        "by_plugin": dict(sorted(by_plugin.items())),
    }


def evaluate_tier_overages(
    tier: str,
    calls: int,
    compute_units: float = 0.0,
    bytes_mb: float = 0.0,
) -> dict[str, Any]:
    """Compare usage totals against tier allowances."""
    if tier not in _TIER_PLANS:
        raise ValueError(f"Unknown tier: {tier!r}")
    if calls < 0 or compute_units < 0 or bytes_mb < 0:
        raise ValueError("Usage quantities must be non-negative")
    plan = _TIER_PLANS[tier]
    over_calls = max(0, int(calls) - plan["included_calls"])
    over_cu = max(0.0, float(compute_units) - plan["included_cu"])
    over_mb = max(0.0, float(bytes_mb) - plan["included_mb"])
    return {
        "tier": tier,
        "has_overage": bool(over_calls or over_cu or over_mb),
        "included": {
            "calls": plan["included_calls"],
            "compute_units": plan["included_cu"],
            "bytes_mb": plan["included_mb"],
        },
        "overage": {
            "calls": over_calls,
            "compute_units": round(over_cu, 2),
            "bytes_mb": round(over_mb, 2),
        },
    }


def calculate_invoice_lines(
    tenant: str,
    tier: str,
    calls: int,
    compute_units: float = 0.0,
    bytes_mb: float = 0.0,
    tax_rate: float = 0.0,
) -> dict[str, Any]:
    """Calculate exact Decimal itemized invoice lines."""
    ov = evaluate_tier_overages(tier, calls, compute_units=compute_units, bytes_mb=bytes_mb)
    plan = _TIER_PLANS[tier]
    lines: list[dict[str, str]] = [
        {"item": f"{tier}_base_subscription", "qty": "1", "amount": str(_money(plan["base_fee"]))},
    ]
    subtotal = plan["base_fee"]

    if ov["overage"]["calls"] > 0:
        amt = _money((Decimal(ov["overage"]["calls"]) / Decimal(1000)) * _UNIT_RATES["call_per_1k"])
        lines.append({"item": "overage_calls_per_1k", "qty": str(ov["overage"]["calls"]), "amount": str(amt)})
        subtotal += amt
    if ov["overage"]["compute_units"] > 0:
        amt = _money((Decimal(str(ov["overage"]["compute_units"])) / Decimal(100)) * _UNIT_RATES["cu_per_100"])
        lines.append({"item": "overage_compute_units", "qty": str(ov["overage"]["compute_units"]), "amount": str(amt)})
        subtotal += amt
    if ov["overage"]["bytes_mb"] > 0:
        amt = _money((Decimal(str(ov["overage"]["bytes_mb"])) / Decimal(100)) * _UNIT_RATES["mb_per_100"])
        lines.append({"item": "overage_bytes_mb", "qty": str(ov["overage"]["bytes_mb"]), "amount": str(amt)})
        subtotal += amt

    tax_dec = Decimal(str(max(0.0, float(tax_rate))))
    tax_amt = _money(subtotal * tax_dec)
    total = _money(subtotal + tax_amt)
    return {
        "tenant": str(tenant),
        "tier": tier,
        "currency": "USD",
        "has_overage": ov["has_overage"],
        "lines": lines,
        "subtotal": str(_money(subtotal)),
        "tax": str(tax_amt),
        "total": str(total),
    }


def forecast_monthly_bill(
    tenant: str,
    tier: str,
    elapsed_days: int,
    calls: int,
    cycle_days: int = 30,
    compute_units: float = 0.0,
    bytes_mb: float = 0.0,
    budget: float | None = None,
) -> dict[str, Any]:
    """Extrapolate month-to-date metered usage across the full billing cycle."""
    if elapsed_days < 1 or cycle_days < elapsed_days:
        raise ValueError("Require 1 <= elapsed_days <= cycle_days")
    scale = cycle_days / elapsed_days
    proj_calls = int(round(calls * scale))
    proj_cu = round(compute_units * scale, 2)
    proj_mb = round(bytes_mb * scale, 2)
    inv = calculate_invoice_lines(tenant, tier, proj_calls, compute_units=proj_cu, bytes_mb=proj_mb)
    proj_total = Decimal(inv["total"])
    over_budget = (proj_total > Decimal(str(budget))) if budget is not None else False
    return {
        "tenant": str(tenant),
        "tier": tier,
        "elapsed_days": elapsed_days,
        "cycle_days": cycle_days,
        "projected_calls": proj_calls,
        "projected_compute_units": proj_cu,
        "projected_bytes_mb": proj_mb,
        "projected_total": inv["total"],
        "over_budget": over_budget,
    }


def render_usage_invoice_md(
    tenant: str,
    tier: str,
    calls: int,
    compute_units: float = 0.0,
    bytes_mb: float = 0.0,
    tax_rate: float = 0.0,
) -> dict[str, Any]:
    """Render Markdown invoice summary."""
    inv = calculate_invoice_lines(tenant, tier, calls, compute_units=compute_units, bytes_mb=bytes_mb, tax_rate=tax_rate)
    lines = [
        f"# Usage Invoice: {inv['tenant']} ({inv['tier']})",
        "",
        "| Line Item | Quantity | Amount (USD) |",
        "| --- | --- | --- |",
    ]
    for item in inv["lines"]:
        lines.append(f"| `{item['item']}` | {item['qty']} | ${item['amount']} |")
    lines.append("")
    lines.append(f"- Subtotal: **${inv['subtotal']}** | Tax: **${inv['tax']}** | Total: **${inv['total']}**")
    return {"invoice": inv, "markdown": "\n".join(lines)}


def handle_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Dispatch an MCP/DSH tool call."""
    args = arguments or {}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be an object"}
    try:
        if tool_name == "rollup_usage_events":
            res = rollup_usage_events(args["events"])
        elif tool_name == "evaluate_tier_overages":
            res = evaluate_tier_overages(
                str(args["tier"]),
                int(args["calls"]),
                compute_units=float(args.get("compute_units", 0.0)),
                bytes_mb=float(args.get("bytes_mb", 0.0)),
            )
        elif tool_name == "calculate_invoice_lines":
            res = calculate_invoice_lines(
                str(args["tenant"]),
                str(args["tier"]),
                int(args["calls"]),
                compute_units=float(args.get("compute_units", 0.0)),
                bytes_mb=float(args.get("bytes_mb", 0.0)),
                tax_rate=float(args.get("tax_rate", 0.0)),
            )
        elif tool_name == "forecast_monthly_bill":
            res = forecast_monthly_bill(
                str(args["tenant"]),
                str(args["tier"]),
                int(args["elapsed_days"]),
                int(args["calls"]),
                cycle_days=int(args.get("cycle_days", 30)),
                compute_units=float(args.get("compute_units", 0.0)),
                bytes_mb=float(args.get("bytes_mb", 0.0)),
                budget=args.get("budget"),
            )
        elif tool_name == "render_usage_invoice_md":
            res = render_usage_invoice_md(
                str(args["tenant"]),
                str(args["tier"]),
                int(args["calls"]),
                compute_units=float(args.get("compute_units", 0.0)),
                bytes_mb=float(args.get("bytes_mb", 0.0)),
                tax_rate=float(args.get("tax_rate", 0.0)),
            )
        else:
            return {"ok": False, "error": f"Unknown tool: {tool_name}"}
        return {"ok": True, "plugin_id": PLUGIN_ID, "tool": tool_name, "result": res}
    except (KeyError, TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting --list-tools, --tool, and --args."""
    parser = argparse.ArgumentParser(prog=PLUGIN_ID, description="Plugin usage metering and billing aggregator")
    parser.add_argument("--list-tools", action="store_true", help="List available tools")
    parser.add_argument("--tool", type=str, help="Tool name to invoke")
    parser.add_argument("--args", type=str, default="{}", help="JSON arguments for the tool")
    parsed = parser.parse_args(argv)

    if parsed.list_tools:
        print(json.dumps({"plugin_id": PLUGIN_ID, "tools": TOOL_SPEC}, ensure_ascii=False, indent=2))
        return 0
    if not parsed.tool:
        parser.error("Provide --list-tools or --tool <name>")
    try:
        payload = json.loads(parsed.args)
    except json.JSONDecodeError as exc:
        print(json.dumps({"ok": False, "error": f"Invalid JSON args: {exc}"}))
        return 2
    out = handle_tool(parsed.tool, payload)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
